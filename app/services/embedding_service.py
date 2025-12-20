"""
Embedding Service Module.

Provides dense and sparse embedding generation using sentence-transformers
and fastembed. Uses thread pool executor to avoid blocking the event loop.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi.concurrency import run_in_threadpool
from sentence_transformers import SentenceTransformer

from app.core.config import Settings, get_settings
from app.core.exceptions import EmbeddingException

# Configure module logger
logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Service for generating dense and sparse embeddings.

    This service uses:
    - SentenceTransformer for dense embeddings (all-MiniLM-L6-v2)
    - FastEmbed for sparse embeddings (Qdrant/bm25)

    Models are loaded once during initialization (singleton pattern).
    All embedding operations run in thread pool to avoid blocking the event loop.

    Attributes:
        settings: Application settings for configuration.
        _dense_model: SentenceTransformer model instance.
        _sparse_model: FastEmbed sparse embedding model instance.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the EmbeddingService.

        Args:
            settings: Optional Settings instance. If not provided,
                     will use the global settings.
        """
        self.settings = settings or get_settings()
        self._dense_model: Optional[SentenceTransformer] = None
        self._sparse_model: Optional[Any] = None
        self._initialized = False

    async def initialize(self) -> None:
        """
        Initialize embedding models.

        Loads models in thread pool to avoid blocking during startup.
        Models are cached and reused for all subsequent requests.

        Raises:
            EmbeddingException: If model loading fails.
        """
        if self._initialized:
            logger.debug("EmbeddingService already initialized")
            return

        try:
            logger.info("Loading embedding models...")

            # Load dense model in thread pool
            self._dense_model = await run_in_threadpool(
                self._load_dense_model
            )
            logger.info(
                "Loaded dense model: %s", self.settings.embedding_model_name
            )

            # Load sparse model in thread pool
            self._sparse_model = await run_in_threadpool(
                self._load_sparse_model
            )
            logger.info(
                "Loaded sparse model: %s", self.settings.sparse_model_name
            )

            self._initialized = True
            logger.info("EmbeddingService initialized successfully")

        except Exception as e:
            logger.error("Failed to initialize embedding models: %s", str(e))
            raise EmbeddingException(
                message="Failed to initialize embedding models",
                details={"error": str(e)},
            ) from e

    def _load_dense_model(self) -> SentenceTransformer:
        """
        Load the dense embedding model (SentenceTransformer).

        Returns:
            SentenceTransformer: The loaded model instance.
        """
        return SentenceTransformer(self.settings.embedding_model_name)

    def _load_sparse_model(self) -> Any:
        """
        Load the sparse embedding model (FastEmbed BM25).

        Returns:
            SparseTextEmbedding: The loaded model instance.
        """
        from fastembed import SparseTextEmbedding

        return SparseTextEmbedding(model_name=self.settings.sparse_model_name)

    async def embed_texts(
        self,
        texts: List[str],
    ) -> Dict[str, List[Any]]:
        """
        Generate dense and sparse embeddings for a list of texts.

        Args:
            texts: List of text strings to embed.

        Returns:
            Dict containing:
                - 'dense': List of dense embedding vectors (List[List[float]])
                - 'sparse': List of sparse embedding dicts with 'indices' and 'values'

        Raises:
            EmbeddingException: If embedding generation fails.
        """
        if not self._initialized:
            raise EmbeddingException(
                message="EmbeddingService not initialized",
                details={"action": "Call initialize() before using"},
            )

        if not texts:
            return {"dense": [], "sparse": []}

        try:
            # Generate dense embeddings in thread pool
            dense_embeddings = await run_in_threadpool(
                self._encode_dense, texts
            )

            # Generate sparse embeddings in thread pool
            sparse_embeddings = await run_in_threadpool(
                self._encode_sparse, texts
            )

            logger.debug(
                "Generated embeddings for %d texts", len(texts)
            )

            return {
                "dense": dense_embeddings,
                "sparse": sparse_embeddings,
            }

        except Exception as e:
            logger.error("Failed to generate embeddings: %s", str(e))
            raise EmbeddingException(
                message="Failed to generate embeddings",
                details={"count": len(texts), "error": str(e)},
            ) from e

    async def embed_query(
        self,
        query: str,
    ) -> Dict[str, Any]:
        """
        Generate dense and sparse embeddings for a single query.

        Args:
            query: The query string to embed.

        Returns:
            Dict containing:
                - 'dense': Dense embedding vector (List[float])
                - 'sparse': Sparse embedding dict with 'indices' and 'values'

        Raises:
            EmbeddingException: If embedding generation fails.
        """
        result = await self.embed_texts([query])
        
        return {
            "dense": result["dense"][0] if result["dense"] else [],
            "sparse": result["sparse"][0] if result["sparse"] else {},
        }

    def _encode_dense(self, texts: List[str]) -> List[List[float]]:
        """
        Encode texts using dense model (CPU-bound, runs in thread pool).

        Args:
            texts: List of texts to encode.

        Returns:
            List of dense embedding vectors.
        """
        embeddings = self._dense_model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return embeddings.tolist()

    def _encode_sparse(self, texts: List[str]) -> List[Dict[str, Any]]:
        """
        Encode texts using sparse model (CPU-bound, runs in thread pool).

        Args:
            texts: List of texts to encode.

        Returns:
            List of sparse embedding dicts with 'indices' and 'values'.
        """
        sparse_embeddings = list(self._sparse_model.embed(texts))
        
        result = []
        for embedding in sparse_embeddings:
            result.append({
                "indices": embedding.indices.tolist(),
                "values": embedding.values.tolist(),
            })
        return result


# Global instance for dependency injection (Singleton)
_embedding_service: Optional[EmbeddingService] = None


async def get_embedding_service() -> EmbeddingService:
    """
    Get the global EmbeddingService instance.

    This function is used for FastAPI dependency injection.

    Returns:
        EmbeddingService: The global embedding service instance.

    Raises:
        EmbeddingException: If service is not initialized.
    """
    global _embedding_service
    if _embedding_service is None:
        raise EmbeddingException(
            message="EmbeddingService not initialized",
            details={"action": "Ensure app startup completes successfully"},
        )
    return _embedding_service


async def init_embedding_service(
    settings: Optional[Settings] = None,
) -> EmbeddingService:
    """
    Initialize the global EmbeddingService instance.

    Should be called during application startup.

    Args:
        settings: Optional Settings instance.

    Returns:
        EmbeddingService: The initialized embedding service.
    """
    global _embedding_service
    _embedding_service = EmbeddingService(settings)
    await _embedding_service.initialize()
    return _embedding_service


async def shutdown_embedding_service() -> None:
    """
    Shutdown the global EmbeddingService instance.

    Should be called during application shutdown.
    """
    global _embedding_service
    if _embedding_service is not None:
        logger.info("Shutting down EmbeddingService")
        _embedding_service = None
