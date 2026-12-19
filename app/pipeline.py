import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.epg import write_epg
from app.parser import ProgramData, parse_message

logger = logging.getLogger(__name__)


class MessageSource(Protocol):
    async def fetch_epg_messages(self, days: int = 7) -> list[tuple[str, datetime]]: ...


class ProgramEnricher(Protocol):
    def enrich(self, programs: list[ProgramData]) -> list[ProgramData]: ...


class GuidePublisher(Protocol):
    def publish(self, content: str, filename: str = "epg.xml") -> bool: ...


@dataclass(frozen=True)
class CycleResult:
    """Observable outcome of a single EPG Cycle."""

    messages_fetched: int
    programs_parsed: int
    published: bool
    skipped_empty: bool = False


async def run_epg_cycle(
    message_source: MessageSource,
    enricher: ProgramEnricher,
    output_path: str | Path,
    publisher: GuidePublisher,
    *,
    days: int = 7,
    now: datetime | None = None,
) -> CycleResult:
    """Execute one EPG Cycle: fetch -> parse -> enrich -> write XMLTV -> publish."""
    messages = await message_source.fetch_epg_messages(days=days)

    programs: list[ProgramData] = []
    for text, msg_date in messages:
        programs.extend(parse_message(text, reference_dt=msg_date))

    if not programs:
        logger.warning(
            "Parsed 0 programs from %d Telegram message(s); skipping XMLTV write and Gist publish.",
            len(messages),
        )
        return CycleResult(
            messages_fetched=len(messages),
            programs_parsed=0,
            published=False,
            skipped_empty=True,
        )

    enriched = await asyncio.to_thread(enricher.enrich, programs)
    xml_content = await asyncio.to_thread(write_epg, enriched, output_path, now=now)
    published = await asyncio.to_thread(publisher.publish, xml_content)

    return CycleResult(
        messages_fetched=len(messages),
        programs_parsed=len(enriched),
        published=published,
        skipped_empty=False,
    )
