from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.config import Settings
from app.espn import ESPNEnricher
from app.pipeline import run_epg_cycle
from app.telegram import EPGTelegramClient

NY_TZ = ZoneInfo("America/New_York")


class FakeTelethonClient:
    def __init__(self, messages, *, connected: bool = False):
        self._messages = messages
        self._connected = connected
        self.start_calls = 0
        self.disconnect_calls = 0

    def is_connected(self) -> bool:
        return self._connected

    async def start(self, phone: str):
        self.start_calls += 1
        self._connected = True

    async def disconnect(self):
        self.disconnect_calls += 1
        self._connected = False

    async def iter_messages(self, chat, limit=None):
        for msg in self._messages:
            yield msg


class FakeMessageSource:
    def __init__(self, messages: list[tuple[str, datetime]]):
        self._messages = messages

    async def fetch_epg_messages(self, days: int = 7) -> list[tuple[str, datetime]]:
        return self._messages


class FakeScoreboardAdapter:
    def fetch_scoreboard(self, sport: str, league: str, params=None) -> dict:
        if (sport, league) == ("football", "nfl"):
            return {
                "leagues": [{"name": "NFL", "logos": [{"href": "https://a.espncdn.com/nfl.png"}]}],
                "events": [
                    {
                        "id": "1",
                        "name": "Detroit Lions at Buffalo Bills",
                        "shortName": "DET @ BUF",
                        "date": "2026-09-20T17:00Z",
                        "competitions": [
                            {
                                "broadcasts": [{"names": ["CBS"]}],
                                "status": {"type": {"state": "pre"}},
                                "venue": {"fullName": "Highmark Stadium", "address": {"city": "Orchard Park"}},
                                "competitors": [],
                            }
                        ],
                    }
                ],
            }
        return {"leagues": [], "events": []}


class RecordingPublisher:
    def __init__(self):
        self.published: list[str] = []

    def publish(self, content: str, filename: str = "epg.xml") -> bool:
        self.published.append(content)
        return True


@pytest.mark.asyncio
async def test_telegram_client_reconnects_and_filters_by_cutoff():
    now = datetime(2026, 9, 20, 12, 0, tzinfo=timezone.utc)
    raw = [
        SimpleNamespace(text="Recent line", date=now - timedelta(hours=2)),
        SimpleNamespace(text="", date=now - timedelta(hours=3)),
        SimpleNamespace(text="Too old", date=now - timedelta(days=10)),
    ]
    fake_telethon = FakeTelethonClient(raw, connected=False)
    settings = Settings(api_id=1, api_hash="h", phone_number="+1", target_chat=-100)
    tg = EPGTelegramClient(settings, client=fake_telethon, now_fn=lambda: now)

    result = await tg.fetch_epg_messages(days=7)

    assert fake_telethon.start_calls == 1
    assert result == [("Recent line", now - timedelta(hours=2))]

    await tg.stop()
    assert fake_telethon.disconnect_calls == 1


@pytest.mark.asyncio
async def test_run_epg_cycle_end_to_end(tmp_path):
    now = datetime(2026, 9, 20, 10, 0, tzinfo=NY_TZ)
    source = FakeMessageSource(
        [("US| NFL LIVE 01: 1pm Lions at Bills", now)]
    )
    enricher = ESPNEnricher(adapter=FakeScoreboardAdapter(), now_fn=lambda: now)
    publisher = RecordingPublisher()
    out_file = tmp_path / "epg.xml"

    result = await run_epg_cycle(source, enricher, out_file, publisher, now=now)

    assert result.messages_fetched == 1
    assert result.programs_parsed == 1
    assert result.published is True
    assert result.skipped_empty is False
    assert out_file.exists()
    assert (tmp_path / "epg.xml.gz").exists()
    assert len(publisher.published) == 1
    assert "Detroit Lions at Buffalo Bills" in publisher.published[0]
    assert "Highmark Stadium" in publisher.published[0]


@pytest.mark.asyncio
async def test_run_epg_cycle_skips_write_and_publish_when_empty(tmp_path):
    now = datetime(2026, 9, 20, 10, 0, tzinfo=NY_TZ)
    source = FakeMessageSource([("not a schedule line", now)])
    enricher = ESPNEnricher(adapter=FakeScoreboardAdapter(), now_fn=lambda: now)
    publisher = RecordingPublisher()
    out_file = tmp_path / "epg.xml"

    result = await run_epg_cycle(source, enricher, out_file, publisher, now=now)

    assert result.skipped_empty is True
    assert result.published is False
    assert not out_file.exists()
    assert publisher.published == []
