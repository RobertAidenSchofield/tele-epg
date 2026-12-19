import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from app.espn._client import (
    ESPNEvent,
    HttpScoreboardAdapter,
    ScoreboardAdapter,
    fetch_league_events,
)
from app.espn._leagues import detect_leagues
from app.espn._matcher import find_best_match
from app.parser import ProgramData

logger = logging.getLogger(__name__)
NY_TZ = ZoneInfo("America/New_York")
NFL_LIVE_MATCH_WINDOW_HOURS = 7 * 24


class ESPNEnricher:
    """Deep module performing Scoreboard Enrichment behind an injectable ScoreboardAdapter seam."""

    def __init__(
        self,
        adapter: ScoreboardAdapter | None = None,
        *,
        now_fn: Callable[[], datetime] | None = None,
        days: int = 7,
    ) -> None:
        self._adapter = adapter if adapter is not None else HttpScoreboardAdapter()
        self._now_fn = now_fn if now_fn is not None else (lambda: datetime.now(NY_TZ))
        self._days = days

    def enrich(self, programs: list[ProgramData]) -> list[ProgramData]:
        """Enrich Programs with official start times, descriptions, icons, and sports."""
        if not programs:
            return []

        leagues = detect_leagues(programs)
        if not leagues:
            logger.info("No ESPN-supported leagues detected. Skipping enrichment.")
            return list(programs)

        now = self._now_fn()
        all_events: list[ESPNEvent] = []
        for sport, league in sorted(leagues):
            all_events.extend(
                fetch_league_events(
                    self._adapter,
                    sport,
                    league,
                    now=now,
                    days=self._days,
                )
            )

        if not all_events:
            logger.warning("No ESPN events fetched. Skipping enrichment.")
            return list(programs)

        logger.info("Enriching %d programs against %d ESPN events", len(programs), len(all_events))

        enriched: list[ProgramData] = []
        matched_count = 0

        for prog in programs:
            max_window = (
                NFL_LIVE_MATCH_WINDOW_HOURS
                if prog.channel_name.upper().startswith("NFL LIVE ")
                else 48
            )
            match = find_best_match(prog, all_events, max_time_diff_hours=max_window)
            if match is not None:
                espn_time_ny = match.start_time.astimezone(NY_TZ)
                enriched.append(
                    replace(
                        prog,
                        title=match.name or prog.title,
                        start_time=espn_time_ny,
                        stop_time=None,
                        desc=match.summary_desc or prog.desc,
                        icon_url=match.icon_url or prog.icon_url,
                        sport=match.sport or prog.sport,
                    )
                )
                matched_count += 1
                logger.info(
                    "Enriched: '%s' on [%s] — %s -> %s",
                    prog.title,
                    prog.channel_name,
                    prog.start_time.strftime("%Y-%m-%d %H:%M %Z"),
                    espn_time_ny.strftime("%Y-%m-%d %H:%M %Z"),
                )
            else:
                enriched.append(prog)

        logger.info("ESPN enrichment complete: %d/%d programs matched", matched_count, len(programs))
        return enriched


def enrich_programs(
    programs: list[ProgramData],
    *,
    adapter: ScoreboardAdapter | None = None,
    now: datetime | None = None,
) -> list[ProgramData]:
    """Convenience entry point for Scoreboard Enrichment."""
    now_fn = (lambda: now) if now is not None else None
    return ESPNEnricher(adapter=adapter, now_fn=now_fn).enrich(programs)


__all__ = [
    "ESPNEnricher",
    "HttpScoreboardAdapter",
    "ScoreboardAdapter",
    "enrich_programs",
]
