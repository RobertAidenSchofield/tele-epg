import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from telethon import TelegramClient

from app.config import Settings

logger = logging.getLogger(__name__)


class EPGTelegramClient:
    """Adapter for fetching Schedule Line messages from a Telegram chat."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._phone_number = settings.phone_number
        self._target_chat = settings.target_chat
        self._now_fn = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        self.client = (
            client
            if client is not None
            else TelegramClient(settings.session_file, settings.api_id, settings.api_hash)
        )

    async def start(self) -> None:
        """Connect and authenticate the Telegram client."""
        logger.info("Connecting to Telegram...")
        await self.client.start(phone=self._phone_number)
        logger.info("Telegram client connected.")

    async def stop(self) -> None:
        """Disconnect the Telegram client if connected."""
        if self.client.is_connected():
            await self.client.disconnect()
            logger.info("Telegram client disconnected.")

    async def fetch_epg_messages(self, days: int = 7) -> list[tuple[str, datetime]]:
        """Fetch (text, post_date) tuples from the last `days` days, reconnecting if needed."""
        if not self.client.is_connected():
            logger.warning("Telegram client was not connected. Attempting to reconnect...")
            await self.start()
            logger.info("Telegram client reconnected.")

        cutoff = self._now_fn() - timedelta(days=days)
        logger.info(
            "Fetching messages from %s from the last %s day(s)...",
            self._target_chat,
            days,
        )

        results: list[tuple[str, datetime]] = []
        async for message in self.client.iter_messages(self._target_chat, limit=None):
            if message.date < cutoff:
                break
            if message.text:
                results.append((message.text, message.date))

        logger.info(
            "Fetched %d messages with text from the last %s day(s).",
            len(results),
            days,
        )
        return results
