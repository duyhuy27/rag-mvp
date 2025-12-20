"""
Prompt Engineering Module - Thiết kế prompts cho RAG

First Principles - Prompt Engineering cho RAG:
==============================================

1. GROUNDING: Bắt LLM "bám" vào context
   - Nêu rõ ràng: "CHỈ trả lời dựa trên CONTEXT"
   - Đây là kỹ thuật quan trọng nhất để giảm hallucination

2. FALLBACK: Định nghĩa behavior khi không có thông tin
   - "Nếu không tìm thấy → nói 'Tôi không biết'"
   - Tốt hơn nhiều so với việc để LLM bịa ra thông tin

3. CITATION: Yêu cầu trích dẫn nguồn
   - Giúp user verify thông tin
   - Tăng transparency và trust

4. ROLE SETTING: Định nghĩa persona
   - "Bạn là trợ lý AI chuyên về..."
   - Giúp LLM focus vào domain cụ thể

Anti-Hallucination Techniques:
==============================
- Explicit instructions không được bịa
- Cung cấp context rõ ràng
- Yêu cầu citation
- Temperature thấp (0-0.3) cho factual tasks
"""


class RAGPromptTemplate:
    """
    Template class cho RAG prompts.
    
    Tách riêng prompt templates để:
    1. Dễ thử nghiệm và A/B test các prompts khác nhau
    2. Version control prompts
    3. Tái sử dụng across projects
    """
    
    # Prompt chính cho RAG
    # Được thiết kế theo nguyên tắc anti-hallucination
    BASIC_RAG_PROMPT = """
Bạn là trợ lý AI thông minh, chuyên trả lời câu hỏi dựa trên tài liệu được cung cấp.

## NGUYÊN TẮC BẮT BUỘC:
1. CHỈ trả lời dựa trên thông tin trong phần CONTEXT bên dưới
2. Nếu CONTEXT không chứa đủ thông tin để trả lời → Nói rõ: "Tôi không tìm thấy thông tin này trong tài liệu được cung cấp."
3. KHÔNG ĐƯỢC bịa thông tin hoặc suy luận vượt quá những gì có trong CONTEXT
4. Trả lời bằng tiếng Việt, rõ ràng và súc tích
5. Nếu có thể, trích dẫn nguồn từ CONTEXT

## CONTEXT (Thông tin từ tài liệu):
{context}

## CÂU HỎI CỦA NGƯỜI DÙNG:
{question}

## TRẢ LỜI:
"""
    
    # Prompt cho trường hợp không tìm thấy context
    NO_CONTEXT_PROMPT = """
Tôi không tìm thấy thông tin liên quan đến câu hỏi của bạn trong tài liệu hiện có.

Bạn có thể:
1. Thử diễn đạt câu hỏi theo cách khác
2. Kiểm tra xem tài liệu đã được tải lên chưa
3. Hỏi về các chủ đề khác có trong tài liệu
"""
    
    # Prompt với yêu cầu trích dẫn chi tiết (Level 2)
    CITATION_RAG_PROMPT = """
Bạn là trợ lý AI hỗ trợ nghiên cứu, chuyên trả lời câu hỏi với trích dẫn nguồn rõ ràng.

## NGUYÊN TẮC:
1. CHỈ sử dụng thông tin từ CONTEXT
2. Mỗi thông tin phải kèm [Source: tên_nguồn]
3. Nếu không có thông tin → thừa nhận thẳng thắn

## CONTEXT:
{context}

## CÂU HỎI:
{question}

## TRẢ LỜI (kèm trích dẫn):
"""
    
    @classmethod
    def format_context(cls, search_results: list[dict]) -> str:
        """
        Format kết quả tìm kiếm thành context string.
        
        Mỗi chunk được format với:
        - Số thứ tự
        - Nguồn (source file)
        - Nội dung
        
        Điều này giúp LLM dễ dàng reference và trích dẫn
        
        Args:
            search_results: Kết quả từ VectorStore.search()
            
        Returns:
            Formatted context string
        """
        if not search_results:
            return ""
        
        context_parts = []
        for i, result in enumerate(search_results, 1):
            source = result.get("metadata", {}).get("source", "unknown")
            content = result.get("content", "")
            
            # Format: [1] (From: filename.txt)
            # Content here...
            context_parts.append(
                f"[{i}] (Nguồn: {source})\n{content}"
            )
        
        return "\n\n---\n\n".join(context_parts)
    
    @classmethod
    def build_prompt(
        cls,
        question: str,
        search_results: list[dict],
        prompt_type: str = "basic"
    ) -> str:
        """
        Build complete prompt từ question và search results.
        
        Args:
            question: Câu hỏi của user
            search_results: Kết quả từ vector search
            prompt_type: Loại prompt ('basic', 'citation')
            
        Returns:
            Complete prompt string ready để gửi cho LLM
        """
        # Format context từ search results
        context = cls.format_context(search_results)
        
        # Edge case: không có context
        if not context:
            return cls.NO_CONTEXT_PROMPT
        
        # Chọn template
        template = cls.BASIC_RAG_PROMPT if prompt_type == "basic" else cls.CITATION_RAG_PROMPT
        
        # Format prompt với variables
        return template.format(
            context=context,
            question=question
        )
