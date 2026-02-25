"""
Embedding Service Module.

Provides dense and sparse embedding generation using Voyage AI or local models.
Supports reranking via Voyage AI rerank-2.5-lite.

Phase 3.8.1: SOTA Stack with Voyage AI integration.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional

from fastapi.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.exceptions import EmbeddingException

# Configure module logger
logger = logging.getLogger(__name__)

# Voyage AI batch limits
VOYAGE_EMBED_BATCH_SIZE = 32  # Max docs per request
VOYAGE_RERANK_BATCH_SIZE = 100  # Max docs per rerank


class EmbeddingService:
    """
    Service for generating dense and sparse embeddings.

    Supports two providers:
    - 'voyage': Voyage AI API (voyage-code-3, 1024 dims) - Production
    - 'local': SentenceTransformer + FastEmbed - Fallback/Development

    Attributes:
        settings: Application settings for configuration.
        _provider: 'voyage' or 'local'.
        _voyage_client: Voyage AI client instance.
        _dense_model: SentenceTransformer model (local only).
        _sparse_model: FastEmbed sparse embedding model.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the EmbeddingService.

        Args:
            settings: Optional Settings instance. If not provided,
                     will use the global settings.
        """
        self._settings = settings or get_settings()
        self._provider = self._settings.embedding_provider.lower()
        self._voyage_client: Optional[Any] = None
        self._dense_model: Optional[Any] = None
        self._sparse_model: Optional[Any] = None
        self._initialized = False

    async def initialize(self) -> None:
        """
        Initialize embedding models based on provider.

        Raises:
            EmbeddingException: If model loading fails.
        """
        if self._initialized:
            logger.debug("EmbeddingService already initialized")
            return

        try:
            if self._provider == "voyage":
                await self._init_voyage()
            else:
                await self._init_local()

            # Always load sparse model for hybrid search
            self._sparse_model = await run_in_threadpool(self._load_sparse_model)
            logger.info("Loaded sparse model: %s", self._settings.sparse_model_name)

            self._initialized = True
            logger.info(
                "EmbeddingService initialized (provider=%s, dims=%d)",
                self._provider,
                self._settings.dense_vector_size,
            )

        except Exception as e:
            logger.error("Failed to initialize EmbeddingService: %s", str(e))
            raise EmbeddingException(
                message="Failed to initialize embedding service",
                details={"provider": self._provider, "error": str(e)},
            ) from e

    async def _init_voyage(self) -> None:
        """Initialize Voyage AI client."""
        try:
            import voyageai
        except ImportError:
            raise EmbeddingException(
                message="voyageai package not installed",
                details={"action": "pip install voyageai"},
            )

        if not self._settings.voyage_api_key:
            raise EmbeddingException(
                message="VOYAGE_API_KEY not set",
                details={"action": "Set VOYAGE_API_KEY in .env"},
            )

        self._voyage_client = voyageai.Client(api_key=self._settings.voyage_api_key)
        logger.info(
            "Initialized Voyage AI client (model=%s)",
            self._settings.voyage_embed_model,
        )

    async def _init_local(self) -> None:
        """Initialize local SentenceTransformer model."""
        from sentence_transformers import SentenceTransformer

        self._dense_model = await run_in_threadpool(
            lambda: SentenceTransformer(self._settings.embedding_model_name)
        )
        logger.info("Loaded local dense model: %s", self._settings.embedding_model_name)

    def _load_sparse_model(self) -> Any:
        """Load the sparse embedding model (FastEmbed BM25)."""
        from fastembed import SparseTextEmbedding

        return SparseTextEmbedding(model_name=self._settings.sparse_model_name)

    # ==================================
    # Dense Embedding Methods
    # ==================================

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
                - 'dense': List of dense embedding vectors
                - 'sparse': List of sparse embedding dicts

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
            # Generate dense embeddings
            if self._provider == "voyage":
                dense_embeddings = await self._embed_voyage(texts)
            else:
                dense_embeddings = await run_in_threadpool(
                    self._encode_dense_local, texts
                )

            # Generate sparse embeddings (always local)
            sparse_embeddings = await run_in_threadpool(self._encode_sparse, texts)

            logger.debug("Generated embeddings for %d texts", len(texts))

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

    async def embed_query(self, query: str) -> Dict[str, Any]:
        """
        Generate dense and sparse embeddings for a single query.

        Args:
            query: The query string to embed.

        Returns:
            Dict containing 'dense' vector and 'sparse' dict.
        """
        result = await self.embed_texts([query])
        return {
            "dense": result["dense"][0] if result["dense"] else [],
            "sparse": result["sparse"][0] if result["sparse"] else {},
        }

    async def _embed_voyage(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings using Voyage AI API with batching.

        CRITICAL: Voyage has payload limits. Batch to 32 docs/request.

        Args:
            texts: List of texts to embed.

        Returns:
            List of embedding vectors (1024 dims each).
        """
        all_embeddings: List[List[float]] = []

        for i in range(0, len(texts), VOYAGE_EMBED_BATCH_SIZE):
            batch = texts[i : i + VOYAGE_EMBED_BATCH_SIZE]

            # Run in thread to avoid blocking event loop
            result = await asyncio.to_thread(
                self._voyage_client.embed,
                batch,
                model=self._settings.voyage_embed_model,
                input_type="document",
            )

            all_embeddings.extend(result.embeddings)

            if len(texts) > VOYAGE_EMBED_BATCH_SIZE:
                logger.debug(
                    "Voyage embed batch %d/%d",
                    min(i + VOYAGE_EMBED_BATCH_SIZE, len(texts)),
                    len(texts),
                )

        return all_embeddings

    def _encode_dense_local(self, texts: List[str]) -> List[List[float]]:
        """Encode texts using local SentenceTransformer model."""
        embeddings = self._dense_model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return embeddings.tolist()

    def _encode_sparse(self, texts: List[str]) -> List[Dict[str, Any]]:
        """Encode texts using sparse model (BM25)."""
        sparse_embeddings = list(self._sparse_model.embed(texts))

        result = []
        for embedding in sparse_embeddings:
            result.append({
                "indices": embedding.indices.tolist(),
                "values": embedding.values.tolist(),
            })
        return result

    # ==================================
    # Reranking Methods (Voyage AI Only)
    # ==================================

    async def rerank_documents(
        self,
        query: str,
        documents: List[str],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Rerank documents using Voyage AI rerank-2.5-lite.

        Args:
            query: The search query.
            documents: List of document texts to rerank.
            top_k: Number of top documents to return.

        Returns:
            List of dicts with 'document', 'index', 'relevance_score' keys,
            sorted by relevance (highest first).

        Raises:
            EmbeddingException: If reranking fails or Voyage not available.
        """
        if self._provider != "voyage":
            logger.warning("Reranking requires Voyage AI. Returning original order.")
            return [
                {"document": doc, "index": i, "relevance_score": 0.0}
                for i, doc in enumerate(documents[:top_k])
            ]

        if not documents:
            return []

        try:
            result = await asyncio.to_thread(
                self._voyage_client.rerank,
                query,
                documents,
                model=self._settings.voyage_rerank_model,
                top_k=min(top_k, len(documents)),
            )

            reranked = []
            for r in result.results:
                reranked.append({
                    "document": documents[r.index],
                    "index": r.index,
                    "relevance_score": r.relevance_score,
                })

            logger.debug(
                "Reranked %d docs -> top %d (model=%s)",
                len(documents),
                len(reranked),
                self._settings.voyage_rerank_model,
            )

            return reranked

        except Exception as e:
            logger.error("Reranking failed: %s", str(e))
            raise EmbeddingException(
                message="Failed to rerank documents",
                details={"query": query[:50], "doc_count": len(documents), "error": str(e)},
            ) from e


# ==================================
# Global Instance (Singleton)
# ==================================

_embedding_service: Optional[EmbeddingService] = None


async def get_embedding_service() -> EmbeddingService:
    """
    Get the global EmbeddingService instance.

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
