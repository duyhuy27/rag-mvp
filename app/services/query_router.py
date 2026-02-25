"""
Query Router Service.

Selects the best RAG pipeline (standard vs deep-search) based on
query complexity, intent, and expected cross-platform tracing needs.
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.services.query_processor import get_query_processor

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RoutingDecision:
    """
    Routing decision for a user query.

    Attributes:
        pipeline: Selected pipeline name ("standard" or "deep_search").
        reasons: Human-readable reasons for the selection.
        domains: Detected domains for transparency.
    """

    pipeline: str
    reasons: List[str]
    domains: List[str]


class QueryRouter:
    """
    Smart router that selects the optimal RAG pipeline.

    Uses simple, transparent heuristics to minimize off-pipeline answers
    and ensure DeepSearch/Graph/Adaptive Context are used when needed.
    """

    def __init__(self) -> None:
        """Initialize the router with shared query processor."""
        self._query_processor = get_query_processor()

    def route(
        self,
        query: str,
        has_graph: bool = True,
        force_deep_search: bool = False,
    ) -> RoutingDecision:
        """
        Determine the best pipeline for a query.

        Args:
            query: User query string.
            has_graph: Whether Neo4j graph context is available.
            force_deep_search: Force deep-search regardless of heuristics.

        Returns:
            RoutingDecision: Pipeline selection with reasons.
        """
        reasons: List[str] = []
        query_lower = query.lower()

        domains = sorted(self._query_processor.detect_domain(query))

        if force_deep_search:
            reasons.append("Forced deep-search by request")
            return RoutingDecision(pipeline="deep_search", reasons=reasons, domains=domains)

        # Heuristic signals for complex queries
        word_count = len(query.split())
        if word_count >= 18:
            reasons.append("Long query suggests multi-step analysis")

        if any(
            token in query_lower
            for token in [
                "luồng",
                "flow",
                "trace",
                "tracing",
                "cross-platform",
                "bridge",
                "methodchannel",
                "invoke",
                "pipeline",
                "debug",
                "error",
                "root cause",
            ]
        ):
            reasons.append("Query implies tracing/debugging")

        if "camera" in domains and "wifi" in domains:
            reasons.append("Multi-domain query (camera + wifi)")

        if has_graph and any(
            token in query_lower for token in ["trace", "cross", "bridge", "methodchannel"]
        ):
            reasons.append("Graph context required for cross-platform trace")

        # Default route decision
        if reasons:
            pipeline = "deep_search"
        else:
            pipeline = "standard"
            reasons.append("Simple query, standard pipeline is sufficient")

        logger.info(
            "Routing decision: pipeline=%s, reasons=%s, domains=%s",
            pipeline,
            reasons,
            domains,
        )
        return RoutingDecision(pipeline=pipeline, reasons=reasons, domains=domains)


# Global instance
_query_router: Optional[QueryRouter] = None


def get_query_router() -> QueryRouter:
    """
    Get global QueryRouter instance.

    Returns:
        QueryRouter: Global router instance.
    """
    global _query_router
    if _query_router is None:
        _query_router = QueryRouter()
    return _query_router
