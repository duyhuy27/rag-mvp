"""
Vector Store Service Module.

Provides async interface to Qdrant vector database with support for
hybrid search (dense + sparse vectors) as per RAG Engineering Standards.
"""

import hashlib
import logging
from typing import Any, Dict, List, Optional

from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from app.core.config import Settings, get_settings
from app.core.exceptions import VectorStoreException

# Configure module logger
logger = logging.getLogger(__name__)


class VectorService:
    """
    Async service for interacting with Qdrant vector database.

    This service provides methods for:
    - Collection management (idempotent creation)
    - Document ingestion with hybrid vectors (dense + sparse)
    - Hybrid search combining dense and sparse retrieval

    Attributes:
        client: AsyncQdrantClient instance for database operations.
        settings: Application settings for configuration.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the VectorService.

        Args:
            settings: Optional Settings instance. If not provided,
                     will use the global settings.
        """
        self.settings = settings or get_settings()
        self._client: Optional[AsyncQdrantClient] = None

    @property
    def client(self) -> AsyncQdrantClient:
        """
        Get the Qdrant client, initializing if necessary.

        Returns:
            AsyncQdrantClient: The async Qdrant client instance.

        Raises:
            VectorStoreException: If client is not connected.
        """
        if self._client is None:
            raise VectorStoreException(
                message="VectorService not connected. Call connect() first.",
                details={"action": "Call VectorService.connect() before using"},
            )
        return self._client

    async def connect(self) -> None:
        """
        Establish connection to Qdrant server.

        Creates an async client connection using configuration from settings.

        Raises:
            VectorStoreException: If connection fails.
        """
        try:
            logger.info("Connecting to Qdrant at %s", self.settings.qdrant_url)
            self._client = AsyncQdrantClient(
                url=self.settings.qdrant_url,
                api_key=self.settings.qdrant_api_key,
                timeout=30,
            )
            logger.info("Successfully connected to Qdrant")
        except Exception as e:
            logger.error("Failed to connect to Qdrant: %s", str(e))
            raise VectorStoreException(
                message="Failed to connect to Qdrant vector database",
                details={"url": self.settings.qdrant_url, "error": str(e)},
            ) from e

    async def disconnect(self) -> None:
        """
        Close connection to Qdrant server.

        Safely closes the async client connection.
        """
        if self._client is not None:
            try:
                await self._client.close()
                logger.info("Disconnected from Qdrant")
            except Exception as e:
                logger.warning("Error during Qdrant disconnect: %s", str(e))
            finally:
                self._client = None

    async def health_check(self) -> Dict[str, Any]:
        """
        Check Qdrant server health and connectivity.

        Pings the Qdrant server to verify it's accessible and returns
        collection information if available.

        Returns:
            Dict containing health status and Qdrant info.

        Raises:
            VectorStoreException: If health check fails.
        """
        try:
            # Get cluster info to verify connectivity
            collections = await self.client.get_collections()
            collection_names = [c.name for c in collections.collections]

            return {
                "status": "healthy",
                "qdrant_url": self.settings.qdrant_url,
                "collections_count": len(collection_names),
                "collections": collection_names,
            }
        except ResponseHandlingException as e:
            logger.error("Qdrant health check failed: %s", str(e))
            raise VectorStoreException(
                message="Qdrant health check failed",
                details={"error": str(e)},
            ) from e
        except Exception as e:
            logger.error("Unexpected error during health check: %s", str(e))
            raise VectorStoreException(
                message="Qdrant health check failed",
                details={"error": str(e)},
            ) from e

    async def ensure_collection_exists(self) -> bool:
        """
        Create collection if it doesn't exist (idempotent).

        Creates a Qdrant collection configured for hybrid search with:
        - Dense vectors: voyage-code-3 (1024 dimensions)
        - Sparse vectors: BM25 via fastembed

        Phase 3.8.1: Auto-deletes collection if vector dimension mismatches.

        This method is idempotent - calling it multiple times with the
        same configuration will not cause errors or duplicate collections.

        Returns:
            bool: True if collection was created, False if it already existed.

        Raises:
            VectorStoreException: If collection creation fails.
        """
        collection_name = self.settings.collection_name

        try:
            # Check if collection already exists
            collections = await self.client.get_collections()
            existing_names = [c.name for c in collections.collections]

            if collection_name in existing_names:
                # Phase 3.8.1: Check vector dimension
                collection_info = await self.client.get_collection(collection_name)
                current_size = collection_info.config.params.vectors.get("dense").size
                expected_size = self.settings.dense_vector_size
                
                if current_size != expected_size:
                    logger.warning(
                        "⚠️ DIMENSION MISMATCH: Collection '%s' has %d dims, expected %d. "
                        "AUTO-DELETING collection for re-ingestion.",
                        collection_name,
                        current_size,
                        expected_size,
                    )
                    await self.client.delete_collection(collection_name)
                    logger.info("Deleted collection '%s'. Will recreate with correct dimensions.", collection_name)
                    # Fall through to create collection
                else:
                    logger.info("Collection '%s' already exists with correct dimensions (%d)", collection_name, current_size)
                    return False
            else:
                # Collection doesn't exist, will create
                pass

            # Create collection with hybrid vector configuration
            logger.info(
                "Creating collection '%s' with hybrid vectors (dense=%d)",
                collection_name,
                self.settings.dense_vector_size,
            )

            await self.client.create_collection(
                collection_name=collection_name,
                vectors_config={
                    # Dense vector configuration for semantic search
                    "dense": models.VectorParams(
                        size=self.settings.dense_vector_size,  # 1024 for voyage-code-3
                        distance=models.Distance.COSINE,
                        on_disk=False,
                    ),
                },
                sparse_vectors_config={
                    # Sparse vector configuration for BM25/keyword search
                    "sparse": models.SparseVectorParams(
                        modifier=models.Modifier.IDF,
                    ),
                },
                # Optimizations for hybrid search
                optimizers_config=models.OptimizersConfigDiff(
                    indexing_threshold=20000,
                ),
                # Enable payload indexing for metadata filtering
                on_disk_payload=True,
            )

            # Create payload indexes for common metadata fields
            # as per RAG Engineering Standards
            payload_fields = [
                ("source", models.PayloadSchemaType.KEYWORD),
                ("repo_name", models.PayloadSchemaType.KEYWORD),
                ("branch", models.PayloadSchemaType.KEYWORD),
                ("file_path", models.PayloadSchemaType.KEYWORD),
                ("author", models.PayloadSchemaType.KEYWORD),
            ]

            for field_name, field_type in payload_fields:
                await self.client.create_payload_index(
                    collection_name=collection_name,
                    field_name=field_name,
                    field_schema=field_type,
                )

            logger.info(
                "Successfully created collection '%s' with hybrid vector support",
                collection_name,
            )
            return True

        except Exception as e:
            logger.error("Failed to create collection '%s': %s", collection_name, str(e))
            raise VectorStoreException(
                message=f"Failed to create collection '{collection_name}'",
                details={"collection_name": collection_name, "error": str(e)},
            ) from e

    @staticmethod
    def generate_chunk_id(source: str, file_path: str, chunk_index: int) -> str:
        """
        Generate a deterministic unique ID for a document chunk.

        This ensures idempotency during ingestion - the same document
        chunk will always have the same ID.

        Args:
            source: The origin type (e.g., "github", "confluence", "manual").
            file_path: The full path to the source file.
            chunk_index: The index of the chunk within the document.

        Returns:
            str: A deterministic hash-based ID for the chunk.
        """
        unique_string = f"{source}:{file_path}:{chunk_index}"
        return hashlib.sha256(unique_string.encode()).hexdigest()[:32]

    async def add_documents(
        self,
        documents: List[Dict[str, Any]],
        dense_vectors: List[List[float]],
        sparse_vectors: List[Dict[str, Any]],
        batch_size: int = 100,
    ) -> int:
        """
        Add documents with hybrid vectors to the collection.

        Uses batch upsert to handle large document sets efficiently
        and avoid Qdrant request size limits.

        Args:
            documents: List of document payloads with metadata.
            dense_vectors: List of dense embedding vectors.
            sparse_vectors: List of sparse vector dicts with 'indices' and 'values'.
            batch_size: Number of documents per batch (default: 100).

        Returns:
            int: Number of documents successfully added.

        Raises:
            VectorStoreException: If document insertion fails.
        """
        if not documents:
            return 0

        collection_name = self.settings.collection_name
        total_added = 0

        try:
            # Build all points first
            points = []
            for i, doc in enumerate(documents):
                # Generate deterministic ID for idempotency
                chunk_id = self.generate_chunk_id(
                    source=doc.get("source", "manual"),
                    file_path=doc.get("file_path", "unknown"),
                    chunk_index=doc.get("chunk_id", i),
                )

                point = models.PointStruct(
                    id=chunk_id,
                    vector={
                        "dense": dense_vectors[i],
                        "sparse": models.SparseVector(
                            indices=sparse_vectors[i]["indices"],
                            values=sparse_vectors[i]["values"],
                        ),
                    },
                    payload=doc,
                )
                points.append(point)

            # Upsert in batches to avoid request size limits
            total_batches = (len(points) + batch_size - 1) // batch_size
            
            for batch_idx in range(0, len(points), batch_size):
                batch = points[batch_idx:batch_idx + batch_size]
                batch_num = batch_idx // batch_size + 1
                
                logger.debug(
                    "Upserting batch %d/%d (%d points)",
                    batch_num,
                    total_batches,
                    len(batch),
                )
                
                await self.client.upsert(
                    collection_name=collection_name,
                    points=batch,
                )
                total_added += len(batch)

            logger.info(
                "Added %d documents to collection '%s' in %d batches",
                total_added,
                collection_name,
                total_batches,
            )
            return total_added

        except Exception as e:
            logger.error("Failed to add documents: %s", str(e))
            raise VectorStoreException(
                message="Failed to add documents to vector store",
                details={"count": len(documents), "added": total_added, "error": str(e)},
            ) from e

    async def hybrid_search(
        self,
        dense_vector: List[float],
        sparse_vector: Dict[str, Any],
        limit: Optional[int] = None,
        score_threshold: float = 0.0,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining dense and sparse retrieval.

        Uses Reciprocal Rank Fusion (RRF) to combine results from
        semantic (dense) and keyword (sparse) search.

        Args:
            dense_vector: Dense embedding vector for semantic search.
            sparse_vector: Sparse vector dict for keyword search.
            limit: Maximum number of results to return.
            score_threshold: Minimum score threshold for results.
            filter_conditions: Optional Qdrant filter conditions.

        Returns:
            List of matching documents with scores.

        Raises:
            VectorStoreException: If search fails.
        """
        collection_name = self.settings.collection_name
        limit = limit or self.settings.retrieval_top_k

        try:
            # Build filter if conditions provided
            query_filter = None
            if filter_conditions:
                query_filter = models.Filter(
                    must=[
                        models.FieldCondition(
                            key=key,
                            match=models.MatchValue(value=value),
                        )
                        for key, value in filter_conditions.items()
                    ]
                )

            # Perform hybrid search using query API
            results = await self.client.query_points(
                collection_name=collection_name,
                prefetch=[
                    # Dense vector search (semantic)
                    models.Prefetch(
                        query=dense_vector,
                        using="dense",
                        limit=limit * 2,  # Fetch more for fusion
                    ),
                    # Sparse vector search (keyword/BM25)
                    models.Prefetch(
                        query=models.SparseVector(
                            indices=sparse_vector["indices"],
                            values=sparse_vector["values"],
                        ),
                        using="sparse",
                        limit=limit * 2,
                    ),
                ],
                query=models.FusionQuery(
                    fusion=models.Fusion.RRF,  # Reciprocal Rank Fusion
                ),
                limit=limit,
                query_filter=query_filter,
                score_threshold=score_threshold,
                with_payload=True,
            )

            # Format results
            formatted_results = []
            for point in results.points:
                result = {
                    "id": point.id,
                    "score": point.score,
                    "payload": point.payload,
                }
                formatted_results.append(result)

            logger.debug("Hybrid search returned %d results", len(formatted_results))
            return formatted_results

        except Exception as e:
            logger.error("Hybrid search failed: %s", str(e))
            raise VectorStoreException(
                message="Hybrid search failed",
                details={"error": str(e)},
            ) from e


# Global instance for dependency injection
_vector_service: Optional[VectorService] = None


async def get_vector_service() -> VectorService:
    """
    Get the global VectorService instance.

    This function is used for FastAPI dependency injection.

    Returns:
        VectorService: The global vector service instance.

    Raises:
        VectorStoreException: If service is not initialized.
    """
    global _vector_service
    if _vector_service is None:
        raise VectorStoreException(
            message="VectorService not initialized",
            details={"action": "Ensure app startup completes successfully"},
        )
    return _vector_service


async def init_vector_service(settings: Optional[Settings] = None) -> VectorService:
    """
    Initialize the global VectorService instance.

    Should be called during application startup.

    Args:
        settings: Optional Settings instance.

    Returns:
        VectorService: The initialized vector service.
    """
    global _vector_service
    _vector_service = VectorService(settings)
    await _vector_service.connect()
    await _vector_service.ensure_collection_exists()
    return _vector_service


async def shutdown_vector_service() -> None:
    """
    Shutdown the global VectorService instance.

    Should be called during application shutdown.
    """
    global _vector_service
    if _vector_service is not None:
        await _vector_service.disconnect()
        _vector_service = None
