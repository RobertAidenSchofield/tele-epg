import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

import requests

logger = logging.getLogger(__name__)

ESPN_BASE_URL = "https://site.api.espn.com/apis/site/v2/sports"
NY_TZ = ZoneInfo("America/New_York")


class ScoreboardAdapter(Protocol):
    """Seam for fetching raw ESPN scoreboard JSON for a sport and league."""

    def fetch_scoreboard(
        self,
        sport: str,
        league: str,
        params: dict[str, str | int] | None = None,
    ) -> dict: ...


class HttpScoreboardAdapter:
    """Production HTTP adapter for ESPN's public scoreboard endpoints."""

    def __init__(self, base_url: str = ESPN_BASE_URL, timeout: int = 15) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def fetch_scoreboard(
        self,
        sport: str,
        league: str,
        params: dict[str, str | int] | None = None,
    ) -> dict:
        url = f"{self._base_url}/{sport}/{league}/scoreboard"
        response = requests.get(url, params=params, timeout=self._timeout)
        response.raise_for_status()
        return response.json()


@dataclass(frozen=True)
class ESPNEvent:
    """A normalized event parsed from an ESPN scoreboard payload."""

    espn_id: str
    name: str
    short_name: str
    start_time: datetime
    broadcast: str
    status: str
    sport: str = ""
    league_name: str = ""
    venue: str = ""
    summary_desc: str = ""
    icon_url: str = ""


def _parse_event(
    event_data: dict,
    sport: str = "",
    league_name: str = "",
    default_logo: str = "",
) -> ESPNEvent | None:
    try:
        date_str = event_data.get("date", "")
        start_time = datetime.fromisoformat(date_str.replace("Z", "+00:00"))

        name = event_data.get("name", "")
        short_name = event_data.get("shortName", "")

        broadcast = ""
        status = "pre"
        venue_str = ""
        icon_url = default_logo

        competitions = event_data.get("competitions", [])
        if competitions:
            comp = competitions[0]

            broadcasts = comp.get("broadcasts", [])
            if broadcasts:
                names = broadcasts[0].get("names", [])
                if names:
                    broadcast = names[0]

            status = comp.get("status", {}).get("type", {}).get("state", "pre")

            venue_data = comp.get("venue", {})
            venue_name = venue_data.get("fullName", "")
            city = venue_data.get("address", {}).get("city")
            venue_str = f"{venue_name}, {city}" if (venue_name and city) else venue_name

            for competitor in comp.get("competitors", []):
                logo = competitor.get("team", {}).get("logo", "")
                if logo:
                    icon_url = logo
                    if competitor.get("homeAway") == "home":
                        break

        desc_parts = []
        if league_name:
            desc_parts.append(league_name)
        if venue_str:
            desc_parts.append(f"Live from {venue_str}")
        if broadcast:
            desc_parts.append(f"Broadcast: {broadcast}")

        summary_desc = f"{name} ({' | '.join(desc_parts)})" if desc_parts else name

        return ESPNEvent(
            espn_id=str(event_data.get("id", "")),
            name=name,
            short_name=short_name,
            start_time=start_time,
            broadcast=broadcast,
            status=status,
            sport=sport,
            league_name=league_name,
            venue=venue_str,
            summary_desc=summary_desc,
            icon_url=icon_url,
        )
    except Exception as e:
        logger.warning("Failed to parse ESPN event: %s", e)
        return None


def _extract_league_meta(data: dict) -> tuple[str, str]:
    leagues = data.get("leagues") or []
    league_info = leagues[0] if leagues else {}
    league_name = league_info.get("name", "")
    logos = league_info.get("logos") or []
    default_logo = logos[0].get("href", "") if logos else ""
    return league_name, default_logo


def fetch_league_events(
    adapter: ScoreboardAdapter,
    sport: str,
    league: str,
    *,
    now: datetime,
    days: int = 7,
) -> list[ESPNEvent]:
    """Fetch, parse, and deduplicate ESPN events for a sport/league window."""
    today = now.astimezone(NY_TZ) if now.tzinfo else now.replace(tzinfo=NY_TZ)
    months = [today.strftime("%Y%m")]
    end_month = (today + timedelta(days=days)).strftime("%Y%m")
    if end_month != months[0]:
        months.append(end_month)

    raw_events: list[dict] = []
    league_name = ""
    default_logo = ""

    for ym in months:
        logger.info("Fetching ESPN events: %s/%s for %s", sport, league, ym)
        try:
            data = adapter.fetch_scoreboard(sport, league, params={"dates": ym, "limit": 500})
            if not league_name:
                league_name, default_logo = _extract_league_meta(data)
            raw_events.extend(data.get("events", []))
        except Exception as e:
            logger.warning("ESPN month request failed for %s/%s (%s): %s", sport, league, ym, e)

    if not raw_events:
        logger.info("Falling back to default scoreboard call for %s/%s", sport, league)
        try:
            data = adapter.fetch_scoreboard(sport, league, params=None)
            if not league_name:
                league_name, default_logo = _extract_league_meta(data)
            raw_events.extend(data.get("events", []))
        except Exception as e:
            logger.warning("ESPN fallback request failed for %s/%s: %s", sport, league, e)
            return []

    events: list[ESPNEvent] = []
    seen_ids: set[str] = set()
    for event_data in raw_events:
        eid = str(event_data.get("id", ""))
        if eid and eid in seen_ids:
            continue
        event = _parse_event(
            event_data,
            sport=sport,
            league_name=league_name,
            default_logo=default_logo,
        )
        if event is not None:
            if eid:
                seen_ids.add(eid)
            events.append(event)

    logger.info("Fetched %d events from ESPN %s/%s", len(events), sport, league)
    return events
