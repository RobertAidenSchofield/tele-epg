import logging
import re
from dataclasses import dataclass
from datetime import datetime

from app.parser._formats import FORMAT_RULES, NY_TZ

logger = logging.getLogger(__name__)


@dataclass
class ProgramData:
    """A normalized Program parsed from a Telegram Schedule Line."""

    channel_name: str
    channel_id: str
    title: str
    start_time: datetime
    stop_time: datetime | None
    desc: str | None = None
    icon_url: str | None = None
    sport: str | None = None


def parse_line(
    line: str,
    reference_dt: datetime | int | None = None,
) -> ProgramData | None:
    """Parse a single Schedule Line into a ProgramData object."""
    stripped = line.strip()
    if not stripped:
        return None

    ref: datetime | int = (
        reference_dt if reference_dt is not None else datetime.now(NY_TZ)
    )

    for rule in FORMAT_RULES:
        match = rule.regex.match(stripped)
        if not match:
            continue
        try:
            groups = match.groupdict()
            channel_name = groups.get("channel", "").strip()
            title = groups.get("title", "").strip()
            channel_id = re.sub(r"[^a-z0-9]", "", channel_name.lower())

            times = rule.parse_times(match, ref)
            if times is None:
                continue
            start_time, stop_time = times

            return ProgramData(
                channel_name=channel_name,
                channel_id=channel_id,
                title=title,
                start_time=start_time,
                stop_time=stop_time,
            )
        except (ValueError, KeyError) as e:
            logger.warning(
                "Failed to parse line with rule '%s': %s | Error: %s",
                rule.name,
                stripped,
                e,
            )
            continue

    return None


def parse_message(
    text: str,
    reference_dt: datetime | int | None = None,
) -> list[ProgramData]:
    """Parse a multi-line Telegram message into a list of ProgramData objects."""
    results: list[ProgramData] = []
    for line in text.splitlines():
        parsed = parse_line(line, reference_dt)
        if parsed is not None:
            results.append(parsed)
        elif line.strip():
            logger.warning("Unparsed EPG line: %s", line.strip())
    return results


__all__ = ["ProgramData", "parse_line", "parse_message"]
