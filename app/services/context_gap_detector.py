"""
Context Gap Detector Service.

Detects missing context and generates clarification questions
to reduce incorrect answers caused by insufficient data.
"""

import logging
import re
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class ContextGapDetector:
    """
    Detect context gaps in retrieved data for a given query.
    """

    def detect_gaps(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        graph_context: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """
        Analyze query and context to detect missing information.

        Args:
            query: User query.
            context_chunks: Retrieved chunks with payload/score metadata.
            graph_context: Optional graph context dictionary.

        Returns:
            Dict with gap details and clarification questions.
        """
        graph_context = graph_context or {}
        missing_entities = self._detect_missing_entities(query, context_chunks)
        confidence_score = self._compute_confidence(context_chunks)
        gap_types: List[str] = []

        if missing_entities:
            gap_types.append("missing_entities")

        if confidence_score < 0.5:
            gap_types.append("low_confidence")

        if self._query_needs_graph(query) and not graph_context.get("has_graph_data"):
            gap_types.append("missing_graph_context")

        clarification_questions = self._build_questions(
            query=query,
            missing_entities=missing_entities,
            confidence_score=confidence_score,
            needs_graph="missing_graph_context" in gap_types,
        )

        return {
            "has_gaps": len(gap_types) > 0,
            "gap_types": gap_types,
            "missing_entities": missing_entities,
            "clarification_questions": clarification_questions,
            "confidence_score": confidence_score,
        }

    def _detect_missing_entities(
        self, query: str, context_chunks: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Detect entities mentioned in query but not present in context.

        Args:
            query: User query.
            context_chunks: Retrieved chunks.

        Returns:
            List of missing entities.
        """
        method_pattern = r"\b([a-z][a-zA-Z0-9_]*)\s*\("
        class_pattern = r"\b([A-Z][a-zA-Z0-9_]*)\b"

        methods = set(re.findall(method_pattern, query))
        classes = set(re.findall(class_pattern, query))
        candidates = methods.union(classes)

        if not candidates:
            return []

        searchable_text = " ".join(
            [
                chunk.get("payload", {}).get("content", "")
                for chunk in context_chunks
            ]
        )

        missing = [
            entity for entity in candidates if entity not in searchable_text
        ]
        return missing[:10]

    def _compute_confidence(self, context_chunks: List[Dict[str, Any]]) -> float:
        """
        Compute confidence score based on retrieval scores.

        Args:
            context_chunks: Retrieved chunks.

        Returns:
            float: Confidence score between 0 and 1.
        """
        if not context_chunks:
            return 0.0

        scores = []
        for chunk in context_chunks:
            score = chunk.get("rerank_score", chunk.get("score", 0.0))
            if isinstance(score, (int, float)):
                scores.append(float(score))

        if not scores:
            return 0.0

        return sum(scores) / len(scores)

    def _query_needs_graph(self, query: str) -> bool:
        """
        Determine if query implies cross-platform tracing.

        Args:
            query: User query.

        Returns:
            bool: True if graph context is required.
        """
        query_lower = query.lower()
        return any(
            token in query_lower
            for token in [
                "bridge",
                "methodchannel",
                "trace",
                "tracing",
                "cross-platform",
                "luồng",
                "liên kết",
            ]
        )

    def _build_questions(
        self,
        query: str,
        missing_entities: List[str],
        confidence_score: float,
        needs_graph: bool,
    ) -> List[str]:
        """
        Build clarification questions based on gaps.

        Args:
            query: User query.
            missing_entities: Entities missing in context.
            confidence_score: Average confidence score.
            needs_graph: Whether graph context is missing.

        Returns:
            List of clarification questions.
        """
        questions: List[str] = []

        if missing_entities:
            questions.append(
                f"Bạn có thể cung cấp file hoặc repo chứa các entity: {', '.join(missing_entities)}?"
            )

        if confidence_score < 0.5:
            questions.append(
                "Context hiện tại có độ tin cậy thấp. Bạn muốn giới hạn theo project tag nào?"
            )

        if needs_graph:
            questions.append(
                "Query cần cross-platform trace. Bạn đã ingest graph cho các repo liên quan chưa?"
            )

        if not questions:
            questions.append(
                "Bạn có thể bổ sung thêm context hoặc file liên quan để tôi trả lời chính xác hơn?"
            )

        return questions


# Global instance
_context_gap_detector: ContextGapDetector | None = None


def get_context_gap_detector() -> ContextGapDetector:
    """
    Get global ContextGapDetector instance.

    Returns:
        ContextGapDetector: Global instance.
    """
    global _context_gap_detector
    if _context_gap_detector is None:
        _context_gap_detector = ContextGapDetector()
    return _context_gap_detector
