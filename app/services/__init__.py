"""
Services Package.

Contains business logic for vector storage, RAG engine, and other services.
"""

from app.services.embedding_service import (
    EmbeddingService,
    get_embedding_service,
    init_embedding_service,
    shutdown_embedding_service,
)
from app.services.rag_engine import (
    RAGEngine,
    get_rag_engine,
    init_rag_engine,
    shutdown_rag_engine,
)
from app.services.vector_store import (
    VectorService,
    get_vector_service,
    init_vector_service,
    shutdown_vector_service,
)

__all__ = [
    "EmbeddingService",
    "get_embedding_service",
    "init_embedding_service",
    "shutdown_embedding_service",
    "RAGEngine",
    "get_rag_engine",
    "init_rag_engine",
    "shutdown_rag_engine",
    "VectorService",
    "get_vector_service",
    "init_vector_service",
    "shutdown_vector_service",
]
