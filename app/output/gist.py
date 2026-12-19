import hashlib
import logging
from collections.abc import Callable
from typing import Any

import requests

logger = logging.getLogger(__name__)


class GistPublisher:
    """Stateful Gist Publisher adapter with SHA-256 deduplication and explicit HTTP timeout."""

    def __init__(
        self,
        token: str,
        gist_id: str,
        *,
        timeout: int = 15,
        http_patch: Callable[..., Any] = requests.patch,
    ) -> None:
        self._token = token
        self._gist_id = gist_id
        self._timeout = timeout
        self._http_patch = http_patch
        self._last_hash: str | None = None

    def publish(self, content: str, filename: str = "epg.xml") -> bool:
        """Publish XMLTV Guide content to GitHub Gist, skipping if unchanged."""
        if not self._token or not self._gist_id:
            logger.error("GitHub Token or Gist ID missing! Skipping Gist upload.")
            return False

        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if self._last_hash == content_hash:
            logger.info("EPG content unchanged; skipping redundant Gist upload.")
            return True

        logger.info("Uploading to GitHub Gist...")
        headers = {
            "Authorization": f"token {self._token}",
            "Accept": "application/vnd.github.v3+json",
        }
        payload = {"files": {filename: {"content": content}}}

        try:
            response = self._http_patch(
                f"https://api.github.com/gists/{self._gist_id}",
                headers=headers,
                json=payload,
                timeout=self._timeout,
            )
            if response.status_code == 200:
                logger.info("SUCCESS: Gist updated.")
                self._last_hash = content_hash
                return True
            logger.error("Gist Upload Failed: %s - %s", response.status_code, response.text)
            return False
        except Exception as e:
            logger.error("Error during Gist upload: %s", e, exc_info=True)
            return False
