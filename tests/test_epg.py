import gzip
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.epg import render_xmltv, write_epg
from app.parser import ProgramData

NY_TZ = ZoneInfo("America/New_York")
FIXED_NOW = datetime(2026, 9, 14, 12, 0, 0, tzinfo=NY_TZ)


def test_render_xmltv_orders_programmes_infers_stop_time_and_omits_orphan_channels():
    stale_prog = ProgramData(
        channel_name="OLD CHANNEL",
        channel_id="oldchannel",
        title="Stale match",
        start_time=FIXED_NOW - timedelta(days=2),
        stop_time=None,
    )
    early = ProgramData(
        channel_name="PREMIER LEAGUE+ 01",
        channel_id="premierleague01",
        title="Early match",
        start_time=FIXED_NOW + timedelta(hours=3),
        stop_time=None,
        sport="soccer",
    )
    late = ProgramData(
        channel_name="PREMIER LEAGUE+ 01",
        channel_id="premierleague01",
        title="Late match",
        start_time=FIXED_NOW + timedelta(hours=5),
        stop_time=None,
        sport="soccer",
    )

    xml_text = render_xmltv([late, stale_prog, early], now=FIXED_NOW)
    root = ET.fromstring(xml_text)

    channels = [c.get("id") for c in root.findall("channel")]
    assert channels == ["premierleague01"]
    assert "oldchannel" not in channels

    programmes = root.findall("programme")
    assert [p.findtext("title") for p in programmes] == ["Early match", "Late match"]
    assert programmes[0].get("stop") == programmes[1].get("start")


def test_render_xmltv_corrects_invalid_stop_time_using_sport_duration():
    start = FIXED_NOW + timedelta(hours=2)
    soccer_bad_stop = ProgramData(
        channel_name="PL 01",
        channel_id="pl01",
        title="Arsenal vs Chelsea",
        start_time=start,
        stop_time=start - timedelta(hours=1),
        sport="soccer",
    )
    football_no_stop = ProgramData(
        channel_name="NFL 01",
        channel_id="nfl01",
        title="Chiefs vs Broncos",
        start_time=start,
        stop_time=None,
        sport="football",
    )
    unknown_sport = ProgramData(
        channel_name="PPV 01",
        channel_id="ppv01",
        title="Special Event",
        start_time=start,
        stop_time=None,
    )

    root = ET.fromstring(render_xmltv([soccer_bad_stop, football_no_stop, unknown_sport], now=FIXED_NOW))
    by_channel = {p.get("channel"): p for p in root.findall("programme")}

    def _duration(elem):
        s = datetime.strptime(elem.get("start"), "%Y%m%d%H%M%S %z")
        e = datetime.strptime(elem.get("stop"), "%Y%m%d%H%M%S %z")
        return e - s

    assert _duration(by_channel["pl01"]) == timedelta(hours=2)
    assert _duration(by_channel["nfl01"]) == timedelta(hours=3, minutes=30)
    assert _duration(by_channel["ppv01"]) == timedelta(hours=3)


def test_write_epg_includes_icon_and_rich_desc_omits_category_and_writes_gzip(tmp_path):
    output_file = tmp_path / "epg.xml"
    prog = ProgramData(
        channel_name="NFL 01",
        channel_id="nfl01",
        title="Denver Broncos at Kansas City Chiefs",
        start_time=FIXED_NOW + timedelta(hours=4),
        stop_time=None,
        desc="NFL Regular Season: Live from Arrowhead",
        icon_url="https://a.espncdn.com/logo.png",
        sport="football",
    )

    xml_text = write_epg([prog], output_file, now=FIXED_NOW)

    assert output_file.exists()
    assert output_file.read_text(encoding="utf-8") == xml_text

    root = ET.fromstring(xml_text)
    p = root.find("programme")
    assert p is not None
    assert p.findtext("desc") == "NFL Regular Season: Live from Arrowhead"
    assert p.find("icon").get("src") == "https://a.espncdn.com/logo.png"
    assert p.find("category") is None

    gz_file = tmp_path / "epg.xml.gz"
    assert gz_file.exists()
    with gzip.open(gz_file, "rb") as f:
        assert f.read().decode("utf-8") == xml_text
