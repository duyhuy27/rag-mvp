"""
Vector Store Module - Lưu trữ và tìm kiếm vectors

First Principles - Vector Store là gì?
======================================
Vector Store là database chuyên biệt để:
1. Lưu trữ vectors (embeddings) - mảng số thực đại diện cho ngữ nghĩa văn bản
2. Tìm kiếm similarity - tìm vectors "gần nhất" với query vector
3. Sử dụng thuật toán ANN (Approximate Nearest Neighbor) để tìm kiếm nhanh

Tại sao dùng ChromaDB + OpenAI Embeddings?
==========================================
- ChromaDB: Open source, chạy local, persistent storage
- OpenAI Embeddings (text-embedding-3-small): 
  + Chất lượng cao hơn default model
  + Không cần download model lớn (80MB)
  + 1536 dimensions, phù hợp cho semantic search

Cosine Similarity vs Euclidean Distance:
========================================
- Cosine: Đo góc giữa 2 vectors, không quan tâm độ dài
  + Phù hợp cho text vì độ dài văn bản khác nhau
  + Giá trị từ -1 đến 1 (1 = giống nhau hoàn toàn)
  
- Euclidean: Đo khoảng cách thực tế trong không gian
  + Bị ảnh hưởng bởi magnitude của vectors
  + Ít phù hợp cho text embeddings
"""

import os
import logging
from typing import Optional
from pathlib import Path

import chromadb
from chromadb.config import Settings

# Import từ module cùng project
import sys
sys.path.append(str(Path(__file__).parent.parent.parent))
from src.ingestion.chunkers import TextChunk

logger = logging.getLogger(__name__)


def get_openai_embedding_function():
    """
    Tạo embedding function cho ChromaDB.
    
    Hiện tại trả về None để dùng default embedding (all-MiniLM-L6-v2).
    Nếu download bị timeout, cần download model thủ công trước.
    """
    # Tạm thời dùng default embedding của ChromaDB
    # Vì OpenAI API key không có quyền truy cập embedding models
    return None


class VectorStoreError(Exception):
    """Exception cho các lỗi liên quan đến Vector Store."""
    pass


class VectorStore:
    """
    Wrapper class cho ChromaDB operations.
    
    Encapsulate tất cả logic tương tác với ChromaDB để:
    1. Dễ thay đổi sang vector store khác sau này (Pinecone, Qdrant, etc.)
    2. Thêm custom logic (logging, error handling)
    3. Đơn giản hóa API cho client code
    
    Attributes:
        collection_name: Tên collection trong ChromaDB
        persist_directory: Thư mục lưu trữ data
        client: ChromaDB client instance
        collection: ChromaDB collection instance
    """
    
    def __init__(
        self,
        collection_name: str = "rag_documents",
        persist_directory: str = "./chroma_db"
    ):
        """
        Khởi tạo Vector Store với ChromaDB.
        
        Args:
            collection_name: Tên collection (giống như table trong SQL)
            persist_directory: Thư mục lưu data (persistent storage)
            
        Tại sao cần persistent storage?
        - Không cần re-embed documents mỗi lần restart
        - Tiết kiệm chi phí API calls (embedding tốn tiền)
        - Production-ready pattern
        """
        self.collection_name = collection_name
        self.persist_directory = persist_directory
        
        # Tạo thư mục nếu chưa tồn tại
        Path(persist_directory).mkdir(parents=True, exist_ok=True)
        
        # Khởi tạo ChromaDB client với persistent storage
        # Settings giúp configure behavior của ChromaDB
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(
                anonymized_telemetry=False  # Tắt telemetry để bảo mật
            )
        )
        
        # Sử dụng OpenAI embeddings thay vì default (tránh download model 80MB)
        self.embedding_function = get_openai_embedding_function()
        
        # Get hoặc create collection với embedding function
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},  # Sử dụng cosine similarity
            embedding_function=self.embedding_function
        )
        
        logger.info(
            f"Initialized VectorStore: collection='{collection_name}', "
            f"persist_dir='{persist_directory}', "
            f"existing_docs={self.collection.count()}"
        )
    
    def add_chunks(
        self,
        chunks: list[TextChunk],
        embedding_function: Optional[callable] = None
    ) -> int:
        """
        Thêm chunks vào vector store.
        
        Flow:
        1. Extract content và metadata từ chunks
        2. Generate unique IDs cho mỗi chunk
        3. Nếu có embedding_function → tự tính embedding
        4. Nếu không → dùng default embedding của ChromaDB
        
        Args:
            chunks: Danh sách TextChunk cần thêm
            embedding_function: Optional, hàm tính embedding custom
            
        Returns:
            Số chunks đã thêm thành công
            
        Note:
            ChromaDB có built-in embedding (all-MiniLM-L6-v2) nếu không cung cấp
            Để dùng OpenAI embeddings, cần truyền embedding_function
        """
        if not chunks:
            logger.warning("No chunks to add to vector store")
            return 0
        
        # Chuẩn bị data cho ChromaDB
        # IDs: Unique identifier cho mỗi document (required)
        # Documents: Nội dung text (optional nếu có embeddings)
        # Metadatas: Thông tin bổ sung (optional, nhưng rất hữu ích)
        ids = []
        documents = []
        metadatas = []
        
        for i, chunk in enumerate(chunks):
            # ID format: source_chunkIndex để dễ trace
            chunk_id = f"{chunk.metadata.source}_{chunk.metadata.chunk_index}"
            ids.append(chunk_id)
            documents.append(chunk.content)
            metadatas.append({
                "source": chunk.metadata.source,
                "chunk_index": chunk.metadata.chunk_index,
                "start_char": chunk.metadata.start_char,
                "end_char": chunk.metadata.end_char
            })
        
        try:
            # Thêm vào collection
            # ChromaDB tự động tạo embeddings nếu không cung cấp
            if embedding_function:
                embeddings = [embedding_function(doc) for doc in documents]
                self.collection.add(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas,
                    embeddings=embeddings
                )
            else:
                # Dùng default embedding của ChromaDB
                self.collection.add(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas
                )
            
            logger.info(f"Added {len(chunks)} chunks to vector store")
            return len(chunks)
            
        except Exception as e:
            logger.error(f"Failed to add chunks: {e}")
            raise VectorStoreError(f"Failed to add chunks: {e}") from e
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        where: Optional[dict] = None
    ) -> list[dict]:
        """
        Tìm kiếm documents tương tự với query.
        
        First Principles - Similarity Search:
        =====================================
        1. Query được convert thành vector (embedding)
        2. Tìm k vectors gần nhất trong database (cosine similarity)
        3. Trả về documents tương ứng với các vectors đó
        
        Args:
            query: Câu query của user
            top_k: Số kết quả tối đa trả về
                   - Nhỏ (3-5): Precise, ít noise
                   - Lớn (10-20): Recall cao, nhưng có thể có noise
            where: Optional metadata filter
                   Ví dụ: {"source": "document1.txt"}
                   
        Returns:
            List of dicts với keys: id, content, metadata, distance
            
        Edge Cases:
        - Query rỗng → return empty list
        - Collection rỗng → return empty list
        """
        # Edge case: query rỗng
        if not query or not query.strip():
            logger.warning("Empty query received")
            return []
        
        # Edge case: collection chưa có documents
        if self.collection.count() == 0:
            logger.warning("Vector store is empty, no documents to search")
            return []
        
        try:
            # Thực hiện similarity search
            results = self.collection.query(
                query_texts=[query],
                n_results=min(top_k, self.collection.count()),  # Không lấy nhiều hơn số docs có
                where=where,
                include=["documents", "metadatas", "distances"]
            )
            
            # Format kết quả
            # ChromaDB trả về nested lists vì có thể query nhiều queries cùng lúc
            formatted_results = []
            
            if results["ids"] and results["ids"][0]:
                for i in range(len(results["ids"][0])):
                    formatted_results.append({
                        "id": results["ids"][0][i],
                        "content": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i],
                        # Distance: 0 = identical, larger = less similar
                        # Với cosine: distance = 1 - similarity
                        "distance": results["distances"][0][i]
                    })
            
            logger.info(f"Search query: '{query[:50]}...' returned {len(formatted_results)} results")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Search failed: {e}")
            raise VectorStoreError(f"Search failed: {e}") from e
    
    def clear(self) -> None:
        """
        Xóa tất cả documents trong collection.
        
        ⚠️ CẢNH BÁO: Thao tác này không thể hoàn tác!
        Chỉ sử dụng trong development/testing.
        """
        # Xóa và tạo lại collection
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=self.embedding_function
        )
        logger.warning(f"Cleared all documents from collection: {self.collection_name}")
    
    def count(self) -> int:
        """Đếm số documents trong collection."""
        return self.collection.count()
