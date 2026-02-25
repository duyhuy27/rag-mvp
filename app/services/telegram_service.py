"""
Telegram Service Module.

Provides async integration to send review reports to Telegram.
"""

import html
import logging
from typing import Optional, Union

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import VectorStoreException

logger = logging.getLogger(__name__)


class TelegramService:
    """
    Async service for Telegram Bot API interactions.

    Attributes:
        settings: Application settings instance.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize TelegramService.

        Args:
            settings: Optional Settings instance.
        """
        self.settings = settings or get_settings()

    async def send_review_report(
        self,
        report: str,
        mr_url: str,
        chat_id: Optional[Union[str, int]] = None,
    ) -> bool:
        """
        Send MR review report to Telegram.

        Args:
            report: Markdown report content.
            mr_url: Merge Request URL for reference.
            chat_id: Optional override for destination chat ID (int or str, e.g. 7790058296).

        Returns:
            bool: True if sent successfully.

        Raises:
            VectorStoreException: If Telegram token or chat ID is missing or send fails.
        """
        token = self.settings.telegram_bot_token
        raw_chat = chat_id or self.settings.telegram_chat_id

        if not token:
            raise VectorStoreException(
                message="Telegram bot token not configured",
                details={"service": "telegram"},
            )
        if raw_chat is None or raw_chat == "":
            raise VectorStoreException(
                message="Telegram chat ID not configured",
                details={"service": "telegram"},
            )

        # Normalize chat_id: Telegram accepts int or str; use int when numeric (matches chat.id from updates)
        try:
            target_chat = int(raw_chat) if isinstance(raw_chat, str) and raw_chat.isdigit() else raw_chat
        except (TypeError, ValueError):
            target_chat = raw_chat

        # Telegram message limit is 4096 characters
        header = "🔍 <b>MR Review Report</b>\n\n<b>MR:</b> " + html.escape(mr_url) + "\n\n"
        max_report_length = 4096 - len(header) - 100  # Reserve space

        # Truncate report if too long
        if len(report) > max_report_length:
            report = report[:max_report_length] + "\n\n<i>... (report truncated)</i>"

        # Escape HTML so report content does not break parse_mode=HTML (<, >, & in code blocks cause 400)
        report_safe = html.escape(report)
        message = header + report_safe
        api_url = f"https://api.telegram.org/bot{token}/sendMessage"

        payload = {
            "chat_id": target_chat,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(api_url, json=payload)
                
                if response.status_code != 200:
                    error_detail = response.text
                    logger.error(
                        "Telegram API error: %d - %s",
                        response.status_code,
                        error_detail,
                    )
                    raise VectorStoreException(
                        message=f"Telegram API error: {response.status_code}",
                        details={"error": error_detail, "status_code": response.status_code},
                    )
                
            logger.info("Telegram report sent successfully to chat %s", target_chat)
            return True
        except VectorStoreException:
            raise
        except Exception as e:
            logger.error("Failed to send Telegram message: %s", str(e))
            raise VectorStoreException(
                message="Failed to send Telegram report",
                details={"error": str(e)},
            ) from e


# Global instance
_telegram_service: Optional[TelegramService] = None


def get_telegram_service() -> TelegramService:
    """
    Get global TelegramService instance.

    Returns:
        TelegramService: Global instance.
    """
    global _telegram_service
    if _telegram_service is None:
        _telegram_service = TelegramService()
    return _telegram_service
