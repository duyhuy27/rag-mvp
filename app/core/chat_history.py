"""
Chat History Management Module.

Provides a simple persistent store for chat history used by the
Streamlit UI and FastAPI backend. History is stored in a JSON file
under the data/ directory, similar to ingestion state tracking.

This is primarily designed for demo and debugging purposes so that
chat conversations can be reloaded after restart or page refresh.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from filelock import FileLock

logger = logging.getLogger(__name__)


CHAT_HISTORY_FILE_PATH = Path("data/chat_history.json")
CHAT_HISTORY_LOCK_PATH = Path("data/chat_history.json.lock")


class ChatHistoryStore:
    """
    Persistent store for chat history.

    Chat messages are stored as a simple JSON list in a file on disk.
    This is intentionally lightweight and optimized for demo workloads,
    not high-concurrency production traffic.

    Methods are thread-safe via a file lock to avoid concurrent writes.
    """

    def __init__(
        self,
        history_file: Path = CHAT_HISTORY_FILE_PATH,
        lock_file: Path = CHAT_HISTORY_LOCK_PATH,
    ) -> None:
        """
        Initialize the chat history store.

        Args:
            history_file: Path to the JSON history file.
            lock_file: Path to the file lock used for synchronization.
        """
        self.history_file = history_file
        self.lock_file = lock_file
        self.file_lock = FileLock(str(self.lock_file), timeout=10)

        # Ensure parent directory exists
        self.history_file.parent.mkdir(parents=True, exist_ok=True)

        # Initialize empty history file if not exists
        self._ensure_history_file_exists()

    def _ensure_history_file_exists(self) -> None:
        """Create an empty history file if it does not exist."""
        if not self.history_file.exists():
            logger.info("Creating new chat history file at %s", self.history_file)
            self._write_history([])

    def _read_history(self) -> List[Dict[str, Any]]:
        """
        Read chat history from disk.

        Returns:
            List of chat message dictionaries.

        Raises:
            ValueError: If the history file is corrupted.
        """
        with self.file_lock:
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, list):
                    raise ValueError("Chat history file must contain a list")
                return data
            except json.JSONDecodeError as exc:
                logger.error("Chat history file corrupted (invalid JSON): %s", exc)
                raise ValueError(f"Corrupted chat history file: {self.history_file}") from exc
            except FileNotFoundError:
                # Should not happen due to initialization, but be defensive
                logger.warning("Chat history file missing, recreating: %s", self.history_file)
                self._write_history([])
                return []

    def _write_history(self, messages: List[Dict[str, Any]]) -> None:
        """
        Write chat history to disk atomically.

        Uses a temp file + rename pattern to avoid partial writes.

        Args:
            messages: List of message dictionaries to persist.
        """
        with self.file_lock:
            temp_file = self.history_file.with_suffix(".tmp")

            try:
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(messages, f, indent=2, ensure_ascii=False)

                temp_file.replace(self.history_file)
                logger.debug("Chat history written atomically (%d messages)", len(messages))
            except Exception as exc:  # noqa: BLE001
                if temp_file.exists():
                    temp_file.unlink()
                logger.error("Failed to write chat history: %s", exc)
                raise

    def get_history(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Get chat history.

        Args:
            limit: Optional maximum number of most recent messages to return.

        Returns:
            List of message dictionaries ordered from oldest to newest.
        """
        messages = self._read_history()
        if limit is not None and limit > 0:
            return messages[-limit:]
        return messages

    def append_turn(
        self,
        user_message: str,
        assistant_message: str,
        *,
        is_deep: bool,
        sources: Optional[List[Dict[str, Any]]] = None,
        reasoning_trace: Optional[List[str]] = None,
        graph_context: Optional[str] = None,
        visualization_queries: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """
        Append a user/assistant turn pair to history.

        This matches the structure expected by the Streamlit UI
        (`role`, `content`, optional `sources`, `reasoning_trace`, etc.).

        Args:
            user_message: Raw user query without @mentions.
            assistant_message: Final answer text from the model.
            is_deep: Whether the answer came from deep-search pipeline.
            sources: Optional list of source documents (for assistant message).
            reasoning_trace: Optional reasoning trace for transparency.
            graph_context: Optional graph context summary string.
            visualization_queries: Optional list of {method_name, channel} for Graph Visualization.
        """
        timestamp = datetime.utcnow().isoformat()
        history = self._read_history()

        # User message entry
        history.append(
            {
                "role": "user",
                "content": user_message,
                "original_query": user_message,
                "is_deep": is_deep,
                "timestamp": timestamp,
            }
        )

        # Assistant message entry
        history.append(
            {
                "role": "assistant",
                "content": assistant_message,
                "sources": sources or [],
                "reasoning_trace": reasoning_trace or [],
                "graph_context": graph_context,
                "is_deep": is_deep,
                "original_query": user_message,
                "timestamp": timestamp,
                "visualization_queries": visualization_queries or [],
            }
        )

        self._write_history(history)

    def reset(self) -> None:
        """
        Reset chat history to an empty list.

        Useful for cleanup or starting a fresh demo.
        """
        logger.info("Resetting chat history file: %s", self.history_file)
        self._write_history([])


# Global instance for simple import/use
chat_history_store = ChatHistoryStore()

