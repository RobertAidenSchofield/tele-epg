import logging
import re

from rapidfuzz import fuzz

from app.espn._client import ESPNEvent
from app.parser import ProgramData

logger = logging.getLogger(__name__)

_NOISE_WORDS = re.compile(
    r"\b(FC|CF|SC|AC|AS|SS|SV|SK|FK|CD|CA|RC|RCD|BSC|TSG|VfB|VfL|1\.)\b",
    re.IGNORECASE,
)
_BROADCAST_QUALIFIER = re.compile(
    r"\s*\([^)]*\b(?:broadcast|commentary|feed|language)\b[^)]*\)",
    re.IGNORECASE,
)
_SEPARATORS = re.compile(r"(?:\b(?:vs\.?|v\.?|at)\b|@)", re.IGNORECASE)
_EXTRA_SPACES = re.compile(r"\s+")


def _normalize(text: str) -> str:
    text = text.lower()
    text = _BROADCAST_QUALIFIER.sub(" ", text)
    text = _NOISE_WORDS.sub("", text)
    text = _SEPARATORS.sub(" ", text)
    return _EXTRA_SPACES.sub(" ", text).strip()


def find_best_match(
    program: ProgramData,
    espn_events: list[ESPNEvent],
    *,
    score_cutoff: int = 65,
    max_time_diff_hours: int = 48,
) -> ESPNEvent | None:
    """Find the ESPNEvent that best matches a parsed Program."""
    if not espn_events:
        return None

    normalized_title = _normalize(program.title)
    if not normalized_title:
        return None

    best_match: ESPNEvent | None = None
    best_score: float = 0

    for event in espn_events:
        time_diff = abs(
            (event.start_time - program.start_time.astimezone(event.start_time.tzinfo)).total_seconds()
        )
        if time_diff > max_time_diff_hours * 3600:
            continue

        score_name = fuzz.token_set_ratio(normalized_title, _normalize(event.name))
        score_short = fuzz.token_set_ratio(normalized_title, _normalize(event.short_name))
        score = max(score_name, score_short)

        if score >= score_cutoff and score > best_score:
            best_score = score
            best_match = event

    if best_match is not None:
        logger.debug(
            "Matched '%s' -> '%s' (score=%.0f)",
            program.title,
            best_match.name,
            best_score,
        )

    return best_match
