"""
Search Service Module.

Provides bridge-aware RAG search that filters results based on
platform bridge method mappings when applicable.

Features:
- Loads bridge registry from data/bridge_registry.json
- Detects bridge method names in queries
- Applies Qdrant file path filters for targeted retrieval
- Falls back to standard search when no bridge methods detected
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from qdrant_client import models

from app.services.vector_store import VectorService

logger = logging.getLogger(__name__)


class BridgeAwareSearch:
    """
    Enhanced search service with bridge method awareness.

    Automatically filters vector search results to only include
    files mapped in the bridge registry when queries mention
    platform bridge method names.
    """

    def __init__(self, vector_service: VectorService, registry_path: Path = None):
        """
        Initialize BridgeAwareSearch.

        Args:
            vector_service: Vector store service for Qdrant operations.
            registry_path: Path to bridge registry JSON (default: data/bridge_registry.json).
        """
        self.vector_service = vector_service
        self.registry_path = registry_path or Path("data/bridge_registry.json")
        self._registry: Optional[Dict[str, Dict]] = None

    @property
    def registry(self) -> Dict[str, Dict]:
        """
        Lazy-load bridge registry.

        Returns:
            Registry dict: {method_name: {dart_paths: [...], kt_paths: [...]}}
        """
        if self._registry is None:
            self._load_registry()
        return self._registry

    def _load_registry(self) -> None:
        """Load bridge registry from JSON file."""
        if not self.registry_path.exists():
            logger.warning(
                "Bridge registry not found at %s. Bridge-aware search disabled.",
                self.registry_path,
            )
            self._registry = {}
            return

        try:
            with self.registry_path.open("r", encoding="utf-8") as f:
                self._registry = json.load(f)
            logger.info(
                "Loaded bridge registry with %d methods from %s",
                len(self._registry),
                self.registry_path,
            )
        except Exception as e:
            logger.error(
                "Failed to load bridge registry from %s: %s",
                self.registry_path,
                e,
            )
            self._registry = {}

    def detect_bridge_methods(self, query: str) -> List[str]:
        """
        Detect bridge method names mentioned in query.

        Args:
            query: User's query string.

        Returns:
            List of detected method names from registry.
        """
        if not self.registry:
            return []

        query_lower = query.lower()
        detected = []

        for method_name in self.registry.keys():
            # Case-insensitive substring match
            if method_name.lower() in query_lower:
                detected.append(method_name)

        if detected:
            logger.info("Detected bridge methods in query: %s", detected)

        return detected

    def get_required_files(self, method_names: List[str]) -> List[str]:
        """
        Get all file paths mapped to given method names.

        Args:
            method_names: List of bridge method names.

        Returns:
            Unique list of file paths (dart_paths + kt_paths).
        """
        required_files = set()

        for method_name in method_names:
            if method_name in self.registry:
                mapping = self.registry[method_name]
                required_files.update(mapping.get("dart_paths", []))
                required_files.update(mapping.get("kt_paths", []))

        files_list = sorted(required_files)
        logger.debug(
            "Bridge methods %s map to %d files", method_names, len(files_list)
        )
        return files_list

    async def hybrid_search(
        self,
        dense_vector: List[float],
        sparse_vector: Dict[str, Any],
        query: str,
        limit: Optional[int] = None,
        score_threshold: float = 0.0,
        additional_filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform bridge-aware hybrid search.

        Automatically applies file path filter when query contains
        bridge method names. Falls back to standard search otherwise.

        Args:
            dense_vector: Dense embedding vector.
            sparse_vector: Sparse BM25 vector.
            query: Original user query (used for bridge detection).
            limit: Max results to return.
            score_threshold: Minimum score threshold.
            additional_filters: Additional Qdrant filter conditions.

        Returns:
            List of search results with scores and payloads.
        """
        # Detect bridge methods in query
        detected_methods = self.detect_bridge_methods(query)

        # Build filter conditions
        filter_conditions = additional_filters.copy() if additional_filters else {}

        if detected_methods:
            # Get required files from registry
            required_files = self.get_required_files(detected_methods)

            if required_files:
                logger.info(
                    "🎯 Bridge-aware search: Filtering to %d files for methods %s",
                    len(required_files),
                    detected_methods,
                )

                # Apply hard filter using Qdrant's MatchAny
                # Note: This requires building a custom Filter object
                # We'll pass this via a special key that vector_store will handle

                # For now, pass as a special key-value pair
                # The vector_store.hybrid_search accepts filter_conditions as Dict
                # but we need MatchAny, so we'll build the Filter here

                # Build Qdrant Filter manually
                qdrant_filter = models.Filter(
                    must=[
                        models.FieldCondition(
                            key="file_path",
                            match=models.MatchAny(any=required_files),
                        )
                    ]
                )

                # Call vector service with custom filter
                # IMPORTANT: We need to modify the call to pass Filter object
                # Since vector_store.hybrid_search expects Dict, we need to adapt

                # Temporary workaround: Store in a way that vector_store can use
                # This requires modifying vector_store.hybrid_search signature
                # For now, we'll use a special marker

                filter_conditions["__qdrant_filter__"] = qdrant_filter
            else:
                logger.warning(
                    "Detected bridge methods %s but no files mapped. Using standard search.",
                    detected_methods,
                )

        # Call underlying vector service
        # Note: We need to handle the __qdrant_filter__ marker
        results = await self._execute_hybrid_search(
            query=query,
            dense_vector=dense_vector,
            sparse_vector=sparse_vector,
            limit=limit,
            score_threshold=score_threshold,
            filter_conditions=filter_conditions,
        )

        logger.info("Bridge-aware search returned %d results", len(results))
        return results

    async def _execute_hybrid_search(
        self,
        query: str,
        dense_vector: List[float],
        sparse_vector: Dict[str, Any],
        limit: Optional[int],
        score_threshold: float,
        filter_conditions: Optional[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Execute hybrid search with proper filter handling.

        Args:
            query: Original user query (used for reranking).
            dense_vector: Dense embedding vector.
            sparse_vector: Sparse BM25 vector.
            limit: Max results.
            score_threshold: Score threshold.
            filter_conditions: Filter dict (may contain __qdrant_filter__ marker).

        Returns:
            Search results.
        """
        # Check for custom Qdrant filter marker
        if filter_conditions and "__qdrant_filter__" in filter_conditions:
            qdrant_filter = filter_conditions.pop("__qdrant_filter__")

            # Call vector service's internal method directly
            # We need to access the client and call query_points manually

            collection_name = self.vector_service.settings.collection_name
            limit = limit or self.vector_service.settings.retrieval_top_k

            try:
                results = await self.vector_service.client.query_points(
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
                    query_filter=qdrant_filter,  # Use custom filter
                    score_threshold=score_threshold,
                    with_payload=True,
                )

                # Format results
                formatted_results = [
                    {
                        "id": point.id,
                        "score": point.score,
                        "payload": point.payload,
                    }
                    for point in results.points
                ]

                return formatted_results

            except Exception as e:
                logger.error("Bridge-aware search failed: %s", str(e))
                # Fallback to standard search
                logger.warning("Falling back to standard search without file filter")
                return await self.vector_service.hybrid_search(
                    query=query,
                    dense_vector=dense_vector,
                    sparse_vector=sparse_vector,
                    limit=limit,
                    score_threshold=score_threshold,
                    filter_conditions=None,
                )

        else:
            # Standard search (no bridge filter)
            return await self.vector_service.hybrid_search(
                query=query,
                dense_vector=dense_vector,
                sparse_vector=sparse_vector,
                limit=limit,
                score_threshold=score_threshold,
                filter_conditions=filter_conditions,
            )


# Global instance
_bridge_search: Optional[BridgeAwareSearch] = None


def get_bridge_search(vector_service: VectorService) -> BridgeAwareSearch:
    """
    Get global BridgeAwareSearch instance.

    Args:
        vector_service: Vector service dependency.

    Returns:
        BridgeAwareSearch instance.
    """
    global _bridge_search
    if _bridge_search is None:
        _bridge_search = BridgeAwareSearch(vector_service)
    return _bridge_search
