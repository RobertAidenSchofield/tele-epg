import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    api_id: int
    api_hash: str
    phone_number: str
    target_chat: int | str
    update_interval_hours: int = 3
    github_token: str = ""
    gist_id: str = ""
    session_file: str = "/app/data/telegram_session"
    epg_output_file: str = "/app/data/epg.xml"

    def validate(self) -> bool:
        """Validate that essential configuration is present."""
        return all([self.api_id, self.api_hash, self.phone_number, self.target_chat])


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Load Settings from an environment mapping without import-time side effects."""
    source = os.environ if env is None else env

    target_chat_raw = source.get("TARGET_CHAT", "").strip()
    target_chat: int | str = target_chat_raw
    if target_chat_raw and target_chat_raw.replace("-", "", 1).isdigit():
        target_chat = int(target_chat_raw)

    api_id_raw = source.get("API_ID", "").strip()
    interval_raw = source.get("UPDATE_INTERVAL_HOURS", "").strip()

    return Settings(
        api_id=int(api_id_raw) if api_id_raw else 0,
        api_hash=source.get("API_HASH", "").strip(),
        phone_number=source.get("PHONE_NUMBER", "").strip(),
        target_chat=target_chat,
        update_interval_hours=int(interval_raw) if interval_raw else 3,
        github_token=source.get("GITHUB_TOKEN", "").strip(),
        gist_id=source.get("GIST_ID", "").strip(),
        session_file=source.get("SESSION_FILE", "/app/data/telegram_session").strip()
        or "/app/data/telegram_session",
        epg_output_file=source.get("EPG_OUTPUT_FILE", "/app/data/epg.xml").strip()
        or "/app/data/epg.xml",
    )
