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
        default="google/gemini-2.0-flash-001",
        description="Default LLM model for generation (Gemini 2.0 Flash)",
    )
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="LLM temperature for generation (0.0-2.0, lower = more focused)",
    )
    llm_max_tokens: int = Field(
        default=3000,
        ge=100,
        le=10000,
        description="Maximum tokens for LLM response",
    )

    # ================================
    # Embedding Configuration (Voyage AI)
    # ================================
    embedding_provider: str = Field(
        default="voyage",
        description="Embedding provider: 'voyage' or 'local'",
    )
    voyage_api_key: str = Field(
        default="",
        description="Voyage AI API key for embeddings and reranking (set in .env)",
    )
    voyage_embed_model: str = Field(
        default="voyage-code-3",
        description="Voyage embedding model (code-optimized)",
    )
    voyage_rerank_model: str = Field(
        default="rerank-2.5-lite",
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

    # ================================
    # Telegram Integration
    # ================================
    telegram_bot_token: str = Field(
        default="",
        description="Telegram bot token for notifications",
    )
    telegram_chat_id: str = Field(
        default="",
        description="Default Telegram chat ID for review reports",
    )

    # ================================
    # Neo4j Graph Database (Phase 4: Cross-Platform Code Review)
    # ================================
    neo4j_uri: str = Field(
        default="bolt://localhost:7687",
        description="Neo4j Bolt connection URI (use bolt://neo4j:7687 in Docker)",
    )
    neo4j_user: str = Field(
        default="neo4j",
        description="Neo4j database username",
    )
    neo4j_password: str = Field(
        default="memoria2026",
        description="Neo4j database password",
    )
    neo4j_database: str = Field(
        default="neo4j",
        description="Neo4j database name (default: neo4j)",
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
