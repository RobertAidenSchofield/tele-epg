import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

NY_TZ = ZoneInfo("America/New_York")
UTC_TZ = ZoneInfo("UTC")

_ET_MARKER = re.compile(r"\bET\b", re.IGNORECASE)
_ISO_TS = r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?"


@dataclass(frozen=True)
class FormatRule:
    name: str
    regex: re.Pattern[str]
    parse_times: Callable[[re.Match[str], datetime | int], tuple[datetime, datetime | None] | None]


def _to_ny(dt: datetime, *, default_tz: ZoneInfo) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(NY_TZ)


def _line_has_et(match: re.Match[str]) -> bool:
    return bool(_ET_MARKER.search(match.string or ""))


def _resolve_ref_dt(ref: datetime | int, source_tz: ZoneInfo) -> datetime:
    if isinstance(ref, datetime):
        aware = ref if ref.tzinfo is not None else ref.replace(tzinfo=NY_TZ)
        return aware.astimezone(source_tz)
    now = datetime.now(source_tz)
    return now.replace(year=ref)


def _parse_iso_to_ny(value: str) -> datetime:
    """Parse an ISO timestamp; offset-free timestamps are always treated as UTC."""
    normalized = value.strip().replace(" ", "T", 1)
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    return _to_ny(dt, default_tz=UTC_TZ)


def _parse_12h_time(raw: str) -> time:
    cleaned = raw.strip().lower().replace(" ", "")
    fmt = "%I:%M%p" if ":" in cleaned else "%I%p"
    return datetime.strptime(cleaned, fmt).time()


def _infer_next_occurrence(
    time_obj: time,
    ref: datetime | int,
    source_tz: ZoneInfo,
) -> datetime:
    ref_dt = _resolve_ref_dt(ref, source_tz)
    candidate = ref_dt.replace(
        hour=time_obj.hour,
        minute=time_obj.minute,
        second=0,
        microsecond=0,
    )
    if candidate < ref_dt:
        candidate += timedelta(days=1)
    return candidate.astimezone(NY_TZ)


# --- Format time parsers ---


def _parse_exact_iso(match: re.Match[str], ref: datetime | int) -> tuple[datetime, datetime]:
    return (
        _parse_iso_to_ny(match.group("start")),
        _parse_iso_to_ny(match.group("stop")),
    )


def _parse_single_iso(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    return (_parse_iso_to_ny(match.group("iso")), None)


def _parse_month_day_et(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    year = ref.year if isinstance(ref, datetime) else ref
    date_str = f"{match.group('month')} {match.group('day')} {year} {match.group('time')}"
    start_dt = datetime.strptime(date_str, "%b %d %Y %I:%M%p")
    return (_to_ny(start_dt, default_tz=NY_TZ), None)


def _parse_us_channel_time(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    time_obj = _parse_12h_time(match.group("time"))
    return (_infer_next_occurrence(time_obj, ref, NY_TZ), None)


def _parse_nfl_time(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    label = (match.group("label") or "").upper()
    if label in {"TNF", "SNF", "MNF"}:
        time_obj = _parse_12h_time(match.group("time"))
        ref_dt = _resolve_ref_dt(ref, NY_TZ)
        target_weekday = {"TNF": 3, "SNF": 6, "MNF": 0}[label]
        days_ahead = (target_weekday - ref_dt.weekday()) % 7
        start_dt = ref_dt.replace(
            hour=time_obj.hour,
            minute=time_obj.minute,
            second=0,
            microsecond=0,
        ) + timedelta(days=days_ahead)
        if start_dt < ref_dt:
            start_dt += timedelta(days=7)
        return (start_dt.astimezone(NY_TZ), None)
    return _parse_us_channel_time(match, ref)


def _parse_kickoff_time(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    time_obj = _parse_12h_time(match.group("kickoff"))
    source_tz = NY_TZ if _line_has_et(match) else UTC_TZ
    return (_infer_next_occurrence(time_obj, ref, source_tz), None)


def _parse_simple_time(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None]:
    time_obj = _parse_12h_time(match.group("time"))
    source_tz = NY_TZ if _line_has_et(match) else UTC_TZ
    return (_infer_next_occurrence(time_obj, ref, source_tz), None)


def _parse_time_only(match: re.Match[str], ref: datetime | int) -> tuple[datetime, None] | None:
    time_text = match.group("time").strip()
    time_obj: time | None = None
    for fmt in ("%H:%M", "%I:%M%p", "%I%p"):
        try:
            time_obj = datetime.strptime(time_text, fmt).time()
            break
        except ValueError:
            continue
    if time_obj is None:
        logger.warning("Could not parse time: %s", time_text)
        return None
    source_tz = NY_TZ if _line_has_et(match) else UTC_TZ
    return (_infer_next_occurrence(time_obj, ref, source_tz), None)


# Ordered list of Schedule Line format rules (most specific first)
FORMAT_RULES: tuple[FormatRule, ...] = (
    FormatRule(
        name="us_nfl_live",
        regex=re.compile(
            r"^(?P<prefix>US)\|\s*"
            r"(?P<channel>NFL LIVE \d{2})\s*:\s*"
            r"(?:(?P<label>TNF|SNF|MNF)\s+)?"
            r"(?P<time>\d{1,2}(?::\d{2})?(?:am|pm))\s+"
            r"(?P<title>.+?)\s*$",
            re.IGNORECASE,
        ),
        parse_times=_parse_nfl_time,
    ),
    FormatRule(
        name="us_channel_colon_time",
        regex=re.compile(
            r"^(?P<prefix>US)\|\s*"
            r"(?P<channel>[^|:\[]+?)\s*:\s*"
            r"(?:(?P<label>[A-Za-z][A-Za-z0-9+&-]*)\s+)?"
            r"(?P<time>\d{1,2}(?::\d{2})?\s*(?:am|pm))\s+"
            r"(?P<title>.+?)\s*$",
            re.IGNORECASE,
        ),
        parse_times=_parse_us_channel_time,
    ),
    FormatRule(
        name="uk_et_schedule",
        regex=re.compile(
            r"^(?P<prefix>UK)\|\s*"
            r"(?P<channel>[^|]+?)\s*\|\s*"
            r"(?P<title>.*?)\s*//\s*"
            r"UK\s+\w{3}\s+\d{1,2}\s+\w{3}\s+"
            r"\d{1,2}:\d{2}(?:am|pm)\s*//\s*"
            r"ET\s+\w{3}\s+"
            r"(?P<day>\d{1,2})\s+"
            r"(?P<month>\w{3})\s+"
            r"(?P<time>\d{1,2}:\d{2}[ap]m)\s*$",
            re.IGNORECASE,
        ),
        parse_times=_parse_month_day_et,
    ),
    FormatRule(
        name="exact_start_stop_iso",
        regex=re.compile(
            rf"^(?P<prefix>PPV|UK|US|AU|CA)\|\s*(?P<channel>[^|:-]+?)\s*(?:\||:|-)\s*"
            rf"(?P<title>.*?)\s+start:(?P<start>{_ISO_TS})\s+stop:(?P<stop>{_ISO_TS})"
        ),
        parse_times=_parse_exact_iso,
    ),
    FormatRule(
        name="pipe_parenthetical_iso",
        regex=re.compile(
            rf"^(?P<prefix>US|UK|AU|CA|PPV)\|\s*(?P<channel>[^|]+?)\s*\|\s*(?P<title>.*?)\s*\((?P<iso>{_ISO_TS})\)"
        ),
        parse_times=_parse_single_iso,
    ),
    FormatRule(
        name="bracket_time_title",
        regex=re.compile(
            r"^(?P<prefix>US|UK|CA|AU|PPV)\|\s*"
            r"(?P<channel>[^|\[]+?)\s*\["
            r"(?P<time>\d{1,2}(?::\d{2})?\s*(?:am|pm))\s+"
            r"(?P<title>[^\]]+)\]$",
            re.IGNORECASE,
        ),
        parse_times=_parse_us_channel_time,
    ),
    FormatRule(
        name="bracket_start_iso",
        regex=re.compile(
            rf"^(?P<prefix>US|UK|CA|AU|PPV)\|\s*"
            rf"(?P<channel>[^|\[]+?)\s*\["
            rf"(?P<title>[^\]]+?)\s+start:(?P<iso>{_ISO_TS})\]$",
            re.IGNORECASE,
        ),
        parse_times=_parse_single_iso,
    ),
    FormatRule(
        name="bracket_tag_parenthetical_iso",
        regex=re.compile(
            rf"^(?P<prefix>PPV|US|UK|CA|AU)\|\s*"
            rf"(?P<channel>.+?\s+\[[^\]]+\]\s+\d{{1,3}})\s+\["
            rf"(?P<title>.+?)\s+\((?P<iso>{_ISO_TS})\)\]$"
        ),
        parse_times=_parse_single_iso,
    ),
    FormatRule(
        name="colon_parenthetical_iso",
        regex=re.compile(
            rf"^(?P<channel>[^:]+?):\s*(?:\d{{4}}\s*)?(?P<title>.+?)\s*\(.+?\)\s*\((?P<iso>{_ISO_TS})\)"
        ),
        parse_times=_parse_single_iso,
    ),
    FormatRule(
        name="espn_plus_et",
        regex=re.compile(
            r"^(?P<channel>ESPN\+ \d{3})\s*:\s*(?P<title>.*?)\s+"
            r"(?P<month>\w{3})\s+(?P<day>\d{1,2})\s+(?P<time>\d{1,2}:\d{2}[ap]m)\s+ET",
            re.IGNORECASE,
        ),
        parse_times=_parse_month_day_et,
    ),
    FormatRule(
        name="ppv_time_only",
        regex=re.compile(
            r"^(?P<prefix>PPV)\|\s*(?P<channel>[^|]+?)\|\s*(?P<time>\d{1,2}:\d{2}(?:[ap]m)?)\s*(?P<title>.*)"
        ),
        parse_times=_parse_time_only,
    ),
    FormatRule(
        name="ppv_kickoff",
        regex=re.compile(
            r"^PPV\|\s*(?P<channel>[^|:-]+?)\s*(?:\||:|-)\s*(?P<title>.*?)\s*,\s*kick-off\s*(?P<kickoff>\d{1,2}(?::\d{2})?\s*[ap]m)",
            re.IGNORECASE,
        ),
        parse_times=_parse_kickoff_time,
    ),
    FormatRule(
        name="ppv_simple_time",
        regex=re.compile(
            r"^PPV\|\s*(?P<channel>[^:]+?)\s*:\s*(?P<title>.*?)\s+(?P<time>\d{1,2}(?::\d{2})?\s*(?:am|pm|AM|PM))\s*$",
            re.IGNORECASE,
        ),
        parse_times=_parse_simple_time,
    ),
)
