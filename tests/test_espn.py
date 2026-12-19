from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.espn import ESPNEnricher, enrich_programs
from app.parser import ProgramData

NY_TZ = ZoneInfo("America/New_York")


class FakeScoreboardAdapter:
    """In-memory ScoreboardAdapter for testing app.espn through its seam."""

    def __init__(self, responses: dict[tuple[str, str, str | None], dict] | None = None, *, fail: bool = False):
        self.responses = responses or {}
        self.fail = fail
        self.calls: list[tuple[str, str, dict | None]] = []

    def fetch_scoreboard(self, sport: str, league: str, params: dict | None = None) -> dict:
        self.calls.append((sport, league, params))
        if self.fail:
            raise RuntimeError("ESPN unavailable")
        dates_key = params.get("dates") if params else None
        return self.responses.get((sport, league, dates_key), {"leagues": [], "events": []})


def _scoreboard_payload(
    league_name: str,
    events: list[dict],
    *,
    league_logo: str = "https://a.espncdn.com/league.png",
) -> dict:
    return {
        "leagues": [{"name": league_name, "logos": [{"href": league_logo}]}],
        "events": events,
    }


def _raw_event(
    event_id: str,
    name: str,
    short_name: str,
    utc_iso: str,
    *,
    broadcast: str = "ESPN",
    venue: str = "Arrowhead Stadium",
    city: str = "Kansas City",
    home_logo: str = "https://a.espncdn.com/home.png",
    away_logo: str = "https://a.espncdn.com/away.png",
    include_competitions: bool = True,
) -> dict:
    event: dict = {
        "id": event_id,
        "name": name,
        "shortName": short_name,
        "date": utc_iso,
    }
    if include_competitions:
        event["competitions"] = [
            {
                "broadcasts": [{"names": [broadcast]}] if broadcast else [],
                "status": {"type": {"state": "pre"}},
                "venue": {"fullName": venue, "address": {"city": city}},
                "competitors": [
                    {"homeAway": "away", "team": {"logo": away_logo}},
                    {"homeAway": "home", "team": {"logo": home_logo}},
                ],
            }
        ]
    return event


def _program(
    title: str,
    channel: str,
    start: datetime,
    *,
    stop: datetime | None = None,
) -> ProgramData:
    return ProgramData(
        channel_name=channel,
        channel_id=channel.lower().replace(" ", ""),
        title=title,
        start_time=start,
        stop_time=stop,
    )


def test_enrichment_parses_json_replaces_time_clears_stop_and_attaches_metadata():
    now = datetime(2026, 9, 14, 12, 0, tzinfo=NY_TZ)
    adapter = FakeScoreboardAdapter(
        {
            ("soccer", "eng.1", "202609"): _scoreboard_payload(
                "English Premier League",
                [
                    _raw_event(
                        "101",
                        "Arsenal at Chelsea",
                        "ARS @ CHE",
                        "2026-09-14T19:00Z",
                        broadcast="USA Net",
                        venue="Stamford Bridge",
                        city="London",
                        home_logo="https://a.espncdn.com/chelsea.png",
                    )
                ],
            )
        }
    )
    prog = _program(
        "Chelsea FC vs Arsenal (Spanish Broadcast)",
        "PREMIER LEAGUE+ 01",
        datetime(2026, 9, 14, 16, 0, tzinfo=NY_TZ),
        stop=datetime(2026, 9, 14, 18, 0, tzinfo=NY_TZ),
    )

    result = enrich_programs([prog], adapter=adapter, now=now)

    assert len(result) == 1
    enriched = result[0]
    assert enriched.channel_name == "PREMIER LEAGUE+ 01"
    assert enriched.title == "Arsenal at Chelsea"
    assert enriched.start_time == datetime(2026, 9, 14, 15, 0, tzinfo=NY_TZ)
    # stop_time must be cleared when ESPN shifts start_time so EPG re-infers sport duration
    assert enriched.stop_time is None
    assert enriched.sport == "soccer"
    assert enriched.icon_url == "https://a.espncdn.com/chelsea.png"
    assert enriched.desc == (
        "Arsenal at Chelsea (English Premier League | Live from Stamford Bridge, London | Broadcast: USA Net)"
    )


def test_cross_month_window_deduplicates_events_and_supports_short_names():
    # Window spans Sep 28 -> Oct 5 (two months: 202609 and 202610)
    now = datetime(2026, 9, 28, 12, 0, tzinfo=NY_TZ)
    dup_event = _raw_event(
        "500",
        "Denver Broncos at Kansas City Chiefs",
        "DEN @ KC",
        "2026-10-01T00:15Z",
    )
    adapter = FakeScoreboardAdapter(
        {
            ("football", "nfl", "202609"): _scoreboard_payload("NFL", [dup_event]),
            ("football", "nfl", "202610"): _scoreboard_payload("NFL", [dup_event]),
        }
    )
    prog = _program("DEN vs KC", "NFL 01", datetime(2026, 9, 30, 19, 0, tzinfo=NY_TZ))

    result = enrich_programs([prog], adapter=adapter, now=now)

    assert [c[2]["dates"] for c in adapter.calls] == ["202609", "202610"]
    assert result[0].title == "Denver Broncos at Kansas City Chiefs"
    assert result[0].start_time == datetime(2026, 9, 30, 20, 15, tzinfo=NY_TZ)


def test_fallback_to_default_scoreboard_when_month_query_is_empty():
    now = datetime(2026, 9, 14, 12, 0, tzinfo=NY_TZ)
    adapter = FakeScoreboardAdapter(
        {
            ("racing", "f1", None): _scoreboard_payload(
                "Formula 1",
                [
                    _raw_event(
                        "777",
                        "Azerbaijan Grand Prix",
                        "AZE GP",
                        "2026-09-15T12:00Z",
                        include_competitions=False,
                    )
                ],
                league_logo="https://a.espncdn.com/f1.png",
            )
        }
    )
    prog = _program("Azerbaijan Grand Prix", "F1 01", datetime(2026, 9, 15, 9, 0, tzinfo=NY_TZ))

    result = enrich_programs([prog], adapter=adapter, now=now)

    assert len(adapter.calls) == 2
    assert adapter.calls[0][2] == {"dates": "202609", "limit": 500}
    assert adapter.calls[1][2] is None
    assert result[0].sport == "racing"
    assert result[0].icon_url == "https://a.espncdn.com/f1.png"


def test_shadowed_leagues_wnba_lpga_and_womens_college_basketball_are_detected():
    now = datetime(2026, 9, 14, 12, 0, tzinfo=NY_TZ)
    adapter = FakeScoreboardAdapter()
    progs = [
        _program("Liberty vs Aces", "WNBA 01", now),
        _program("Tour Championship", "LPGA 01", now),
        _program("UConn vs Stanford", "WOMENS COLLEGE BASKETBALL 01", now),
    ]

    enrich_programs(progs, adapter=adapter, now=now)

    queried_leagues = {(sport, league) for sport, league, _ in adapter.calls}
    assert ("basketball", "wnba") in queried_leagues
    assert ("golf", "lpga") in queried_leagues
    assert ("basketball", "womens-college-basketball") in queried_leagues
    assert ("basketball", "nba") not in queried_leagues
    assert ("golf", "pga") not in queried_leagues


def test_generic_channel_queries_core_leagues_and_nfl_live_uses_7_day_window():
    now = datetime(2026, 9, 14, 12, 0, tzinfo=NY_TZ)
    # Event is 5 days away: outside default 48h window, inside NFL LIVE 7-day window
    nfl_event = _raw_event(
        "900",
        "Detroit Lions at Buffalo Bills",
        "DET @ BUF",
        "2026-09-19T17:00Z",
    )
    adapter = FakeScoreboardAdapter(
        {
            ("football", "nfl", "202609"): _scoreboard_payload("NFL", [nfl_event]),
        }
    )
    nfl_live = _program("Lions at Bills", "NFL LIVE 01", datetime(2026, 9, 14, 13, 0, tzinfo=NY_TZ))
    generic = _program("Lions at Bills", "TNT Sports Event 02", datetime(2026, 9, 14, 13, 0, tzinfo=NY_TZ))

    result = enrich_programs([nfl_live, generic], adapter=adapter, now=now)

    # NFL LIVE matches across 5 days; generic channel rejects because 5 days > 48h
    assert result[0].start_time == datetime(2026, 9, 19, 13, 0, tzinfo=NY_TZ)
    assert result[1].start_time == generic.start_time


def test_adapter_failure_and_unrecognized_channels_return_programs_unchanged():
    now = datetime(2026, 9, 14, 12, 0, tzinfo=NY_TZ)
    prog = _program("Arsenal vs Chelsea", "PREMIER LEAGUE+ 01", now)
    failing_adapter = FakeScoreboardAdapter(fail=True)

    assert ESPNEnricher(adapter=failing_adapter, now_fn=lambda: now).enrich([prog]) == [prog]

    unknown = _program("Random Show", "LOCAL NEWS 01", now)
    idle_adapter = FakeScoreboardAdapter()
    assert enrich_programs([unknown], adapter=idle_adapter, now=now) == [unknown]
    assert idle_adapter.calls == []
    assert enrich_programs([], adapter=idle_adapter, now=now) == []
