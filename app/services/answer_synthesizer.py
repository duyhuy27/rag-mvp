"""
Answer Synthesizer Service.

Normalizes output from different pipelines to a consistent tone
and formatting style for the MEMORIA assistant.
"""

import logging
import re
from typing import List, Optional

logger = logging.getLogger(__name__)


class AnswerSynthesizer:
    """
    Synthesize a consistent, single-voice answer across pipelines.

    This component intentionally makes light-touch normalization to avoid
    distorting model content while ensuring consistent readability.
    """

    def synthesize(
        self,
        answer: str,
        reasoning_trace: Optional[List[str]] = None,
        context_note: Optional[str] = None,
    ) -> str:
        """
        Normalize answer text and optionally append a context note.

        Args:
            answer: Raw answer content from the LLM.
            reasoning_trace: Optional reasoning trace (unused, for future hooks).
            context_note: Optional context note to append for consistency.

        Returns:
            str: Normalized, consistent answer text.
        """
        if not answer:
            logger.warning("Empty answer received for synthesis")
            return "Không có câu trả lời phù hợp với context hiện tại."

        normalized = self._normalize_whitespace(answer)

        if context_note:
            normalized = f"{normalized}\n\n{context_note.strip()}"

        return normalized

    def _normalize_whitespace(self, text: str) -> str:
        """
        Normalize whitespace and trim excessive blank lines.

        Args:
            text: Raw text to normalize.

        Returns:
            str: Cleaned text.
        """
        trimmed = text.strip()
        # Collapse 3+ newlines into 2 newlines
        normalized = re.sub(r"\n{3,}", "\n\n", trimmed)
        return normalized


# Global instance
_answer_synthesizer: Optional[AnswerSynthesizer] = None


def get_answer_synthesizer() -> AnswerSynthesizer:
    """
    Get global AnswerSynthesizer instance.

    Returns:
        AnswerSynthesizer: Global synthesizer instance.
    """
    global _answer_synthesizer
    if _answer_synthesizer is None:
        _answer_synthesizer = AnswerSynthesizer()
    return _answer_synthesizer
