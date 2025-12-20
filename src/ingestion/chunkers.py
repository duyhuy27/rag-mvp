"""
Text Chunking Module - Chia văn bản thành các đoạn nhỏ

First Principles - Tại sao cần Chunking?
========================================
1. LLM có giới hạn context window (GPT-4: 8K-128K tokens)
2. Embedding models hoạt động tốt nhất với đoạn văn ngắn (200-1000 tokens)
3. Retrieval chính xác hơn khi chunk focused vào một chủ đề
4. Chi phí API tính theo token → chunk nhỏ = tiết kiệm hơn

Chiến lược Chunking:
====================
- Fixed-size: Chia theo số characters/tokens cố định (đơn giản, nhưng có thể cắt giữa câu)
- Sentence-based: Chia theo câu (giữ ngữ nghĩa nhưng chunk size không đều)
- Semantic: Chia theo ý nghĩa/topic (phức tạp, cần NLP)
- Recursive: Thử nhiều separator theo thứ tự ưu tiên (LangChain default)

Module này implement:
- chunk_text(): Fixed-size chunking cơ bản
- smart_chunk(): Recursive chunking thông minh hơn
"""

import re
import logging
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ChunkMetadata:
    """
    Metadata đi kèm với mỗi chunk.
    
    Tại sao cần metadata?
    - Truy vết nguồn gốc (source document)
    - Debug: biết chunk từ vị trí nào trong document
    - Sau này có thể filter chunks theo metadata
    """
    source: str  # File nguồn
    chunk_index: int  # Thứ tự chunk trong document
    start_char: int  # Vị trí bắt đầu trong document gốc
    end_char: int  # Vị trí kết thúc


@dataclass
class TextChunk:
    """
    Đại diện cho một chunk văn bản.
    
    Attributes:
        content: Nội dung text của chunk
        metadata: Thông tin về nguồn gốc chunk
    """
    content: str
    metadata: ChunkMetadata


def chunk_text(
    text: str,
    chunk_size: int = 500,
    chunk_overlap: int = 50,
    source: str = "unknown"
) -> list[TextChunk]:
    """
    Chia văn bản thành các chunks với kích thước cố định.
    
    First Principles - Tham số quan trọng:
    ======================================
    - chunk_size = 500 characters:
      + Tương đương ~100-125 tokens (tiếng Anh)
      + Đủ lớn để chứa 1-2 đoạn văn hoàn chỉnh
      + Đủ nhỏ để embedding model capture ý chính
      
    - chunk_overlap = 50 characters (10% of chunk_size):
      + Tránh mất thông tin ở ranh giới giữa 2 chunks
      + Nếu một ý nằm vắt ngang 2 chunks, overlap giúp giữ context
      + Trade-off: overlap lớn → nhiều chunks hơn → chi phí storage cao hơn
    
    Args:
        text: Văn bản cần chia
        chunk_size: Số ký tự tối đa mỗi chunk
        chunk_overlap: Số ký tự overlap giữa các chunks liền kề
        source: Tên file nguồn (để tracking)
        
    Returns:
        Danh sách TextChunk objects
        
    Edge Cases:
        - Text rỗng → return empty list
        - Text ngắn hơn chunk_size → return 1 chunk
    """
    # Edge case: text rỗng
    if not text or not text.strip():
        logger.warning("Received empty text for chunking")
        return []
    
    # Edge case: text ngắn hơn chunk_size
    if len(text) <= chunk_size:
        logger.info(f"Text shorter than chunk_size, returning single chunk")
        return [TextChunk(
            content=text.strip(),
            metadata=ChunkMetadata(
                source=source,
                chunk_index=0,
                start_char=0,
                end_char=len(text)
            )
        )]
    
    chunks: list[TextChunk] = []
    start = 0
    chunk_index = 0
    
    while start < len(text):
        # Tính vị trí kết thúc chunk
        end = start + chunk_size
        
        # Nếu chưa hết text, cố gắng cắt ở cuối câu để tránh cắt giữa từ
        if end < len(text):
            # Tìm dấu chấm, chấm hỏi, chấm than gần nhất trước vị trí end
            # Đây là heuristic đơn giản để cắt ở cuối câu
            last_sentence_end = max(
                text.rfind(".", start, end),
                text.rfind("?", start, end),
                text.rfind("!", start, end),
                text.rfind("\n", start, end)  # Cũng cắt ở newline
            )
            
            # Nếu tìm thấy điểm cắt tốt (không quá gần start), sử dụng nó
            # Threshold: ít nhất 50% chunk_size để tránh chunks quá nhỏ
            if last_sentence_end > start + chunk_size // 2:
                end = last_sentence_end + 1
        
        # Trích xuất chunk content
        chunk_content = text[start:end].strip()
        
        if chunk_content:  # Chỉ thêm nếu có nội dung
            chunks.append(TextChunk(
                content=chunk_content,
                metadata=ChunkMetadata(
                    source=source,
                    chunk_index=chunk_index,
                    start_char=start,
                    end_char=end
                )
            ))
            chunk_index += 1
        
        # Di chuyển start position, trừ đi overlap
        start = end - chunk_overlap
    
    logger.info(f"Created {len(chunks)} chunks from text ({len(text)} chars)")
    return chunks


def smart_chunk(
    text: str,
    chunk_size: int = 500,
    chunk_overlap: int = 50,
    source: str = "unknown"
) -> list[TextChunk]:
    """
    Chunking thông minh - Ưu tiên cắt theo cấu trúc tự nhiên của văn bản.
    
    Chiến lược Recursive Splitting (tương tự LangChain):
    =====================================================
    Thử các separator theo thứ tự ưu tiên:
    1. Paragraph breaks (\\n\\n) - Ranh giới tự nhiên nhất
    2. Single newlines (\\n) - Thường là bullet points hoặc list items
    3. Sentences (. ? !) - Giữ ngữ nghĩa câu hoàn chỉnh
    4. Words (spaces) - Fallback, tránh cắt giữa từ
    
    Tại sao thứ tự này?
    - Paragraph = 1 ý hoàn chỉnh → chunk tốt nhất
    - Sentence = 1 mệnh đề → acceptable
    - Word = vẫn đọc được, nhưng có thể mất context
    
    Args:
        text: Văn bản cần chia
        chunk_size: Kích thước tối đa mỗi chunk
        chunk_overlap: Overlap giữa các chunks
        source: Nguồn file
        
    Returns:
        Danh sách TextChunk objects
    """
    if not text or not text.strip():
        return []
    
    # Bước 1: Chia theo paragraph trước
    paragraphs = text.split("\n\n")
    
    chunks: list[TextChunk] = []
    current_chunk = ""
    current_start = 0
    chunk_index = 0
    char_position = 0
    
    for para in paragraphs:
        para = para.strip()
        if not para:
            char_position += 2  # Account for \n\n
            continue
        
        # Nếu thêm paragraph này vào chunk hiện tại vẫn dưới limit
        if len(current_chunk) + len(para) + 2 <= chunk_size:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
                current_start = char_position
        else:
            # Lưu chunk hiện tại nếu có content
            if current_chunk:
                chunks.append(TextChunk(
                    content=current_chunk,
                    metadata=ChunkMetadata(
                        source=source,
                        chunk_index=chunk_index,
                        start_char=current_start,
                        end_char=char_position
                    )
                ))
                chunk_index += 1
            
            # Nếu paragraph đơn lẻ quá dài, cần chia nhỏ hơn
            if len(para) > chunk_size:
                # Fallback về fixed-size chunking cho paragraph dài
                sub_chunks = chunk_text(para, chunk_size, chunk_overlap, source)
                for sub_chunk in sub_chunks:
                    sub_chunk.metadata.chunk_index = chunk_index
                    chunks.append(sub_chunk)
                    chunk_index += 1
                current_chunk = ""
            else:
                current_chunk = para
                current_start = char_position
        
        char_position += len(para) + 2  # +2 for \n\n
    
    # Xử lý chunk cuối cùng
    if current_chunk:
        chunks.append(TextChunk(
            content=current_chunk,
            metadata=ChunkMetadata(
                source=source,
                chunk_index=chunk_index,
                start_char=current_start,
                end_char=len(text)
            )
        ))
    
    logger.info(f"Smart chunking: {len(chunks)} chunks from {len(paragraphs)} paragraphs")
    return chunks
