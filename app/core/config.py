"""
Application Configuration Module.

Uses Pydantic Settings to load and validate environment variables.
All configuration values are centralized here for easy management.
"""

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    This class uses Pydantic Settings to automatically load values from
    environment variables and .env files. All settings are validated
    and type-checked at startup.

    Attributes:
        qdrant_url: URL of the Qdrant vector database server.
        qdrant_api_key: Optional API key for Qdrant Cloud authentication.
        collection_name: Name of the Qdrant collection for storing vectors.
        openrouter_api_key: API key for OpenRouter LLM access.
        llm_model: Default LLM model to use for generation.
        embedding_model_name: HuggingFace model name for dense embeddings.
        sparse_model_name: FastEmbed model name for sparse embeddings (BM25).
        dense_vector_size: Dimension of dense embedding vectors.
        retrieval_top_k: Number of documents to retrieve for RAG.
        debug_mode: Enable debug mode for additional logging.
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ================================
    # Qdrant Configuration
    # ================================
    qdrant_url: str = Field(
        default="http://localhost:6333",
        description="URL of the Qdrant vector database server",
    )
    qdrant_api_key: Optional[str] = Field(
        default=None,
        description="Optional API key for Qdrant Cloud",
    )
    collection_name: str = Field(
        default="team_brain",
        description="Name of the Qdrant collection",
    )

    # ================================
    # LLM Configuration
    # ================================
    openrouter_api_key: str = Field(
        default="",
        description="API key for OpenRouter",
    )
    llm_model: str = Field(
        default="x-ai/grok-code-fast-1",
        description="Default LLM model for generation (Grok for code)",
    )

    # ================================
    # Embedding Configuration (Voyage AI)
    # ================================
    embedding_provider: str = Field(
        default="voyage",
        description="Embedding provider: 'voyage' or 'local'",
    )
    voyage_api_key: str = Field(
        default="pa-yqI0qYWKxQUaApYs_xTOSRPp_0FMCYUNXUxFyF9hjcB",
        description="Voyage AI API key for embeddings and reranking",
    )
    voyage_embed_model: str = Field(
        default="voyage-code-3",
        description="Voyage embedding model (code-optimized)",
    )
    voyage_rerank_model: str = Field(
        default="rerank-lite-1",
        description="Voyage reranker model",
    )
    # Legacy local models (fallback only)
    embedding_model_name: str = Field(
        default="all-MiniLM-L6-v2",
        description="HuggingFace model for dense embeddings (local fallback)",
    )
    sparse_model_name: str = Field(
        default="Qdrant/bm25",
        description="FastEmbed model for sparse embeddings",
    )
    dense_vector_size: int = Field(
        default=1024,
        description="Dimension of dense embedding vectors (1024 for voyage-code-3)",
    )

    # ================================
    # RAG Configuration
    # ================================
    chunk_size: int = Field(
        default=1500,
        description="Maximum characters per chunk",
    )
    chunk_overlap: int = Field(
        default=200,
        description="Overlap characters between chunks",
    )
    retrieval_top_k: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Number of documents to retrieve",
    )

    # ================================
    # Application Settings
    # ================================
    debug_mode: bool = Field(
        default=False,
        description="Enable debug mode",
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level",
    )

    # ================================
    # GitLab Integration
    # ================================
    gitlab_url: str = Field(
        default="https://gitlab.com",
        description="GitLab instance URL",
    )
    gitlab_token: str = Field(
        default="",
        description="GitLab personal access token",
    )
    gitlab_verify_ssl: bool = Field(
        default=True,
        description="Verify SSL certificates for GitLab API calls",
    )


@lru_cache
def get_settings() -> Settings:
    """
    Get cached application settings.

    Uses LRU cache to ensure settings are only loaded once,
    improving performance and consistency across the application.

    Returns:
        Settings: The application settings instance.
    """
    return Settings()
