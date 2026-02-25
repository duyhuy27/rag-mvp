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
        query: str,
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
            query: The search query string (used for reranking).
            dense_vector: Dense embedding vector for semantic search.
            sparse_vector: Sparse vector dict for keyword search.
            limit: Maximum number of results to return.
            score_threshold: Minimum score threshold for results.
            filter_conditions: Optional Qdrant filter conditions.

        Returns:
            List of matching documents with scores. Results are post-processed
            with file-type boosting so that:
            - Controller/Service files are boosted (score × 1.5)
            - Platform Interface files are penalized (score × 0.7)
            The boosted score is returned in the `boosted_score` field and
            used for final ranking.

        Raises:
            VectorStoreException: If search fails.
        """
        collection_name = self.settings.collection_name
        # Tăng default limit lên 10 để lấy nhiều context hơn cho LLM
        limit = limit or max(10, self.settings.retrieval_top_k)

        try:
            # Build filter if conditions provided
            query_filter = None
            if filter_conditions:
                must_conditions = []
                for key, value in filter_conditions.items():
                    # Support $in operator for multi-value matching (e.g., project_tag IN [ProjectA, ProjectB])
                    if isinstance(value, dict) and "$in" in value:
                        must_conditions.append(
                            models.FieldCondition(
                                key=key,
                                match=models.MatchAny(any=value["$in"]),
                            )
                        )
                    else:
                        # Simple equality match
                        must_conditions.append(
                            models.FieldCondition(
                                key=key,
                                match=models.MatchValue(value=value),
                            )
                        )
                
                query_filter = models.Filter(must=must_conditions)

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

            # Format results with Priority Re-ranking (File Type Boosting)
            formatted_results = []
            for point in results.points:
                payload = point.payload or {}
                file_path = str(payload.get("file_path", "")).lower()

                # Default multiplier
                boost_multiplier = 1.0

                # 1) Boost Controller / Service files (application logic)
                # Example targets:
                #   - wifi_list_controller.dart
                #   - wifi_service.dart / wifi_repository_service.dart
                if "controller" in file_path or "service" in file_path:
                    boost_multiplier *= 1.5

                # 2) Penalize Platform Interface files (interface / abstract layers)
                # Example targets:
                #   - oh_camera_sdk_platform_interface.dart
                if "platform_interface" in file_path or file_path.endswith(
                    "_platform_interface.dart"
                ):
                    boost_multiplier *= 0.7

                boosted_score = (point.score or 0.0) * boost_multiplier

                result = {
                    "id": point.id,
                    "score": point.score,
                    "boosted_score": boosted_score,
                    "payload": point.payload,
                }
                formatted_results.append(result)

            # Sort by boosted score so that controller/service files like
            # `wifi_list_controller.dart` are ranked above pure interface
            # files such as `oh_camera_sdk_platform_interface.dart`.
            formatted_results.sort(
                key=lambda item: item.get("boosted_score", item.get("score", 0.0)),
                reverse=True,
            )

            # Step: Rerank with Voyage (if available and more than 1 result)
            if len(formatted_results) > 1:
                try:
                    from app.services.embedding_service import get_embedding_service
                    
                    embedding_service = await get_embedding_service()
                    
                    # Extract documents for reranking
                    docs = [r["payload"].get("content", "") for r in formatted_results]
                    
                    # Call Voyage Rerank API
                    rerank_results = await embedding_service.rerank_documents(
                        query=query,
                        documents=docs,
                        top_k=len(formatted_results),  # Rerank all results
                    )
                    
                    # Reorder formatted_results by reranked indices
                    reranked = []
                    for item in rerank_results:
                        original_result = formatted_results[item["index"]]
                        original_result["rerank_score"] = item["relevance_score"]
                        reranked.append(original_result)
                    
                    formatted_results = reranked
                    logger.debug(f"Reranked {len(reranked)} results with Voyage")
                
                except Exception as e:
                    # Non-blocking: If reranker fails, continue with original results
                    logger.warning(f"Reranker failed (non-blocking): {e}. Using original ranking.")
            
            # Step: Apply code metrics boosting (Phase 4 - Week 4)
            # Boost scores based on code importance metrics
            for result in formatted_results:
                payload = result["payload"]
                base_score = result.get("rerank_score", result.get("score", 0.0))
                
                # Metric 1: Import count (files imported by others are important)
                imported_by = payload.get("imported_by", [])
                if isinstance(imported_by, list):
                    import_count = len(imported_by)
                else:
                    import_count = 0
                import_boost = min(1.2, 1.0 + (import_count * 0.05))  # Max 1.2x boost
                
                # Metric 2: Call frequency (methods called frequently are important)
                # This requires graph data from Neo4j - skip if not available
                call_frequency = payload.get("call_frequency", 0)
                if isinstance(call_frequency, (int, float)):
                    call_boost = min(1.3, 1.0 + (call_frequency * 0.1))  # Max 1.3x boost
                else:
                    call_boost = 1.0
                
                # Metric 3: Recent changes (git history)
                days_since_change = payload.get("days_since_last_commit", 365)
                if isinstance(days_since_change, (int, float)):
                    recency_boost = 1.1 if days_since_change < 30 else 1.0
                else:
                    recency_boost = 1.0
                
                # Metric 4: Chunk type priority (functions > classes > paragraphs)
                chunk_type = payload.get("chunk_type", "paragraph")
                if chunk_type == "function" or chunk_type == "method":
                    type_boost = 1.15
                elif chunk_type == "class":
                    type_boost = 1.1
                else:
                    type_boost = 1.0
                
                # Combine all boosts
                final_score = base_score * import_boost * call_boost * recency_boost * type_boost
                result["final_score"] = final_score
                
                # Log boost details for debugging (only if any boost is applied)
                if import_boost > 1.0 or call_boost > 1.0 or recency_boost > 1.0 or type_boost > 1.0:
                    logger.debug(
                        f"Code metrics boost for {payload.get('file_path', 'unknown')}: "
                        f"base={base_score:.3f} → final={final_score:.3f} "
                        f"(import={import_boost:.2f}x, call={call_boost:.2f}x, "
                        f"recency={recency_boost:.2f}x, type={type_boost:.2f}x)"
                    )
            
            # Re-sort by final_score
            formatted_results.sort(key=lambda x: x.get("final_score", x.get("rerank_score", x.get("score", 0.0))), reverse=True)

            logger.debug("Hybrid search returned %d results (with code metrics boosting)", len(formatted_results))
            return formatted_results

        except Exception as e:
            logger.error("Hybrid search failed: %s", str(e))
            raise VectorStoreException(
                message="Hybrid search failed",
                details={"error": str(e)},
            ) from e

    async def scroll_by_file_path(
        self,
        file_path_pattern: str,
        limit: int = 10,
        project_tags: Optional[List[str]] = None,
        exact_match: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve chunks filtered by file_path pattern (no vector search needed).

        Used for gap-fill retrieval when specific files are missing from results.
        Uses Qdrant scroll API to fetch points matching the file_path filter.

        Args:
            file_path_pattern: Substring to match in file_path (e.g. 'OHTuyaCameraDevice').
            limit: Maximum number of chunks to return.
            project_tags: Optional project tag filter.
            exact_match: If True, use exact match instead of substring.

        Returns:
            List of matching documents with payloads.
        """
        collection_name = self.settings.collection_name

        try:
            must_conditions = []

            # File path filter
            if exact_match:
                must_conditions.append(
                    models.FieldCondition(
                        key="file_path",
                        match=models.MatchValue(value=file_path_pattern),
                    )
                )
            else:
                # Qdrant keyword index supports MatchText for substring search
                # Fallback: use MatchValue if MatchText not supported
                must_conditions.append(
                    models.FieldCondition(
                        key="file_path",
                        match=models.MatchText(text=file_path_pattern),
                    )
                )

            # Project tag filter
            if project_tags:
                must_conditions.append(
                    models.FieldCondition(
                        key="project_tag",
                        match=models.MatchAny(any=project_tags),
                    )
                )

            scroll_filter = models.Filter(must=must_conditions)

            # Use scroll to get points without vector query
            points, _next_offset = await self.client.scroll(
                collection_name=collection_name,
                scroll_filter=scroll_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,  # Skip vectors for speed
            )

            results = []
            for point in points:
                results.append({
                    "id": point.id,
                    "score": 0.5,  # Neutral score for gap-fill results
                    "payload": point.payload,
                    "gap_fill": True,  # Flag to identify gap-filled chunks
                })

            logger.info(
                "scroll_by_file_path('%s'): found %d chunks (limit=%d, exact=%s)",
                file_path_pattern, len(results), limit, exact_match,
            )
            return results

        except Exception as e:
            logger.warning("scroll_by_file_path failed for '%s': %s", file_path_pattern, e)
            return []

    async def ensure_feedback_collection_exists(self) -> None:
        """
        Create the user_experience_memory collection for feedback storage.
        
        This collection stores human-verified corrections with the same hybrid
        vector configuration as the main collection.
        
        Raises:
            VectorStoreException: If collection creation fails.
        """
        collection_name = "user_experience_memory"
        
        try:
            # Check if collection exists
            collections = await self.client.get_collections()
            exists = any(c.name == collection_name for c in collections.collections)
            
            if exists:
                logger.debug(f"Feedback collection '{collection_name}' already exists")
                return
            
            # Create collection with hybrid vectors
            logger.info(f"Creating feedback collection: {collection_name}")
            await self.client.create_collection(
                collection_name=collection_name,
                vectors_config={
                    "dense": models.VectorParams(
                        size=self.settings.dense_vector_size,
                        distance=models.Distance.COSINE,
                    ),
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(
                        index=models.SparseIndexParams(),
                    ),
                },
            )
            
            # Create payload indexes
            await self.client.create_payload_index(
                collection_name=collection_name,
                field_name="project_tag",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
            await self.client.create_payload_index(
                collection_name=collection_name,
                field_name="source",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
            
            logger.info(f"✅ Feedback collection '{collection_name}' created successfully")
            
        except Exception as e:
            logger.error(f"Failed to create feedback collection: {e}")
            raise VectorStoreException(
                message="Failed to create feedback collection",
                details={"collection": collection_name, "error": str(e)},
            ) from e

    async def add_feedback_document(self, feedback_doc: Dict[str, Any]) -> None:
        """
        Add a single feedback document to the user_experience_memory collection.
        
        Args:
            feedback_doc: Feedback document with id, content, vectors, and metadata.
            
        Raises:
            VectorStoreException: If document storage fails.
        """
        collection_name = "user_experience_memory"
        
        try:
            # Upsert the feedback document
            await self.client.upsert(
                collection_name=collection_name,
                points=[
                    models.PointStruct(
                        id=feedback_doc["id"],
                        vector={
                            "dense": feedback_doc["dense_vector"],
                            "sparse": models.SparseVector(
                                indices=feedback_doc["sparse_vector"]["indices"],
                                values=feedback_doc["sparse_vector"]["values"],
                            ),
                        },
                        payload=feedback_doc["metadata"],
                    )
                ],
            )
            
            logger.info(f"✅ Feedback document stored: {feedback_doc['id']}")
            
        except Exception as e:
            logger.error(f"Failed to store feedback document: {e}")
            raise VectorStoreException(
                message="Failed to store feedback document",
                details={"feedback_id": feedback_doc.get("id"), "error": str(e)},
            ) from e

    async def search_feedback(
        self,
        dense_vector: List[float],
        sparse_vector: Dict[str, Any],
        project_tags: List[str],
        limit: int = 3,
        score_threshold: float = 0.8,
    ) -> List[Dict[str, Any]]:
        """
        Search the feedback collection for relevant corrections.
        
        Args:
            dense_vector: Dense embedding vector.
            sparse_vector: Sparse vector dict.
            project_tags: List of project tags to filter by.
            limit: Maximum number of results.
            score_threshold: Minimum similarity threshold.
            
        Returns:
            List of matching feedback documents.
            
        Raises:
            VectorStoreException: If search fails.
        """
        collection_name = "user_experience_memory"
        
        try:
            # Build project tag filter
            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="project_tag",
                        match=models.MatchAny(any=project_tags),
                    )
                ]
            )
            
            # Perform hybrid search
            results = await self.client.query_points(
                collection_name=collection_name,
                prefetch=[
                    models.Prefetch(
                        query=dense_vector,
                        using="dense",
                        limit=limit * 2,
                    ),
                    models.Prefetch(
                        query=models.SparseVector(
                            indices=sparse_vector["indices"],
                            values=sparse_vector["values"],
                        ),
                        using="sparse",
                        limit=limit * 2,
                    ),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit,
                query_filter=query_filter,
                score_threshold=score_threshold,
                with_payload=True,
            )
            
            # Format results
            formatted_results = []
            for point in results.points:
                formatted_results.append({
                    "id": point.id,
                    "score": point.score,
                    "payload": point.payload,
                })
            
            logger.debug(f"Feedback search returned {len(formatted_results)} results")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Feedback search failed: {e}")
            raise VectorStoreException(
                message="Feedback search failed",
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
    await _vector_service.ensure_feedback_collection_exists()  # Create feedback collection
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
