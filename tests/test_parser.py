import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from app.parser import ProgramData, parse_line, parse_message

NY_TZ = ZoneInfo("America/New_York")


def test_iso_timestamp_is_always_utc_even_when_title_contains_et():
    line = "US| ESPN+ 001 | GMA`s 50 States in 50 Weeks Jul 04 1:07AM ET (2026-07-04 01:07:01)"
    result = parse_line(line, 2026)

    assert result is not None
    assert result.channel_id == "espn001"
    assert result.title.startswith("GMA`s 50 States")
    assert result.start_time == datetime(2026, 7, 3, 21, 7, 1, tzinfo=NY_TZ)
    assert result.start_time.strftime("%z") == "-0400"


def test_exact_start_stop_iso_converted_from_utc():
    line = (
        "UK| SETANTA EVENT 01 - Mainz vs. Frankfurt "
        "start:2026-09-18 18:30:00 stop:2026-09-18 20:30:00"
    )
    result = parse_line(line, 2026)

    assert result is not None
    assert result.channel_id == "setantaevent01"
    assert result.title == "Mainz vs. Frankfurt"
    assert result.start_time == datetime(2026, 9, 18, 14, 30, 0, tzinfo=NY_TZ)
    assert result.stop_time == datetime(2026, 9, 18, 16, 30, 0, tzinfo=NY_TZ)


def test_uk_et_schedule_line_returns_program_data():
    line = (
        "UK| PREMIER LEAGUE+ 01 | Aston Villa vs Arsenal "
        "// UK Mon 31 Aug 8:00pm // ET Mon 31 Aug 3:00pm"
    )
    result = parse_line(line, 2026)

    assert result is not None
    assert isinstance(result, ProgramData)
    assert result.channel_id == "premierleague01"
    assert result.title == "Aston Villa vs Arsenal"
    assert result.start_time.strftime("%Y-%m-%d %H:%M %z") == "2026-08-31 15:00 -0400"
    assert result.stop_time is None


def test_reference_dt_anchors_kickoff_et_and_simple_utc():
    ref_dt = datetime(2026, 5, 10, 14, 0, 0, tzinfo=NY_TZ)
    et_result = parse_line("PPV| UFC 300 | Main Card, kick-off 10pm ET", ref_dt)
    assert et_result is not None
    assert et_result.start_time == datetime(2026, 5, 10, 22, 0, 0, tzinfo=NY_TZ)

    utc_ref = datetime(2026, 9, 20, 11, 0, 0, tzinfo=NY_TZ)
    utc_result = parse_line("PPV| BOXING : Canelo vs Crawford 9:00pm", utc_ref)
    assert utc_result is not None
    assert utc_result.start_time == datetime(2026, 9, 20, 17, 0, 0, tzinfo=NY_TZ)


def test_nfl_live_lines_resolve_weekday_labels_in_eastern_time():
    lines = [
        "US| NFL LIVE 01: TNF 8:15pm Lions at Bills",
        "US| NFL LIVE 02: 1pm Panthers at Falcons",
        "US| NFL LIVE 10: 4:05pm Jaguars at Broncos",
        "US| NFL LIVE 15: SNF 8:20pm Colts at Chiefs",
        "US| NFL LIVE 16: MNF 8:15pm Giants at Rams",
    ]
    # Naive reference_dt must deterministically normalize to America/New_York
    results = parse_message("\n".join(lines), datetime(2026, 9, 20, 10, 0))

    assert len(results) == 5
    assert results[0].channel_id == "nfllive01"
    assert results[0].title == "Lions at Bills"
    assert results[0].start_time.strftime("%Y-%m-%d %H:%M %z") == "2026-09-24 20:15 -0400"
    assert results[2].start_time.hour == 16
    assert results[3].start_time.strftime("%Y-%m-%d %H:%M") == "2026-09-20 20:20"
    assert results[4].start_time.strftime("%Y-%m-%d %H:%M") == "2026-09-21 20:15"


def test_bracketed_ncaaf_mlb_and_nba_bg_formats():
    lines = [
        "US| NCAAF 21 [12:30pm Cornell at Georgetown]",
        "US| NCAAF 23 [1pm Dayton at Drake]",
        "US| NCAAF 71 [11:59pm San Jose State at Hawai'i]",
        "US| MLB LIVE 01 [White Sox x Guardians start:2026-10-03 18:00:00]",
        "US| NBA LIVE [BG] 06 [Pistons vs Suns (Suns In_Arena) (2026-10-05 19:00:15)]",
    ]
    results = parse_message("\n".join(lines), datetime(2026, 10, 3, 10, 0, tzinfo=NY_TZ))

    assert len(results) == 5
    assert (results[0].channel_id, results[0].title) == ("ncaaf21", "Cornell at Georgetown")
    assert (results[0].start_time.hour, results[0].start_time.minute) == (12, 30)
    assert (results[1].channel_id, results[1].start_time.hour) == ("ncaaf23", 13)
    assert (results[2].channel_id, results[2].title) == ("ncaaf71", "San Jose State at Hawai'i")
    assert (results[3].channel_id, results[3].title) == ("mlblive01", "White Sox x Guardians")
    assert results[3].start_time == datetime(2026, 10, 3, 14, 0, 0, tzinfo=NY_TZ)
    assert (results[4].channel_id, results[4].title) == (
        "nbalivebg06",
        "Pistons vs Suns (Suns In_Arena)",
    )


def test_flexible_iso_and_generic_us_variants():
    lines = [
        "US| SPORTS 01: 7:30pm Rangers at Capitals",
        "CA| SPORTS 01 | Event (2026-09-18T20:00Z)",
        "PPV| UFC [BG] 2 [Event (2026-09-18 20:00)]",
        "CA| SPORTS 02 : Event start:2026-09-18T20:00 stop:2026-09-18T22:00",
    ]
    results = parse_message("\n".join(lines), datetime(2026, 9, 18, 12, 0, tzinfo=NY_TZ))

    assert len(results) == 4
    assert results[0].start_time.hour == 19 and results[0].start_time.minute == 30
    assert results[1].channel_id == "sports01"
    assert results[2].channel_id == "ufcbg2"
    assert results[3].stop_time is not None and results[3].stop_time > results[3].start_time


def test_unparsed_lines_are_logged(caplog):
    with caplog.at_level(logging.WARNING):
        results = parse_message("THIS IS NOT A SCHEDULE LINE\n   \n", 2026)

    assert results == []
    assert "Unparsed EPG line: THIS IS NOT A SCHEDULE LINE" in caplog.text
