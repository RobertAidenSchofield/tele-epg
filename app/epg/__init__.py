import gzip
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
from xml.dom import minidom
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from app.parser import ProgramData

logger = logging.getLogger(__name__)
NY_TZ = ZoneInfo("America/New_York")

DEFAULT_SPORT_DURATIONS: dict[str, timedelta] = {
    "soccer": timedelta(hours=2),
    "basketball": timedelta(hours=2, minutes=30),
    "baseball": timedelta(hours=2, minutes=45),
    "football": timedelta(hours=3, minutes=30),
    "mma": timedelta(hours=3, minutes=30),
    "boxing": timedelta(hours=3, minutes=30),
    "hockey": timedelta(hours=2, minutes=30),
    "tennis": timedelta(hours=2, minutes=30),
    "golf": timedelta(hours=4),
    "racing": timedelta(hours=2, minutes=30),
    "australian-football": timedelta(hours=2, minutes=30),
}
FALLBACK_DURATION = timedelta(hours=3)


def _get_default_duration(sport: str | None) -> timedelta:
    if sport and sport.lower() in DEFAULT_SPORT_DURATIONS:
        return DEFAULT_SPORT_DURATIONS[sport.lower()]
    return FALLBACK_DURATION


def _format_xmltv_datetime(value: datetime) -> str:
    return value.strftime("%Y%m%d%H%M%S %z")


def _prettify_xml(elem: ET.Element) -> str:
    rough_string = ET.tostring(elem, "utf-8")
    reparsed = minidom.parseString(rough_string)
    xml_declaration, rest_of_xml = reparsed.toprettyxml(indent="  ").split("\n", 1)
    return f'{xml_declaration}\n<!DOCTYPE tv SYSTEM "xmltv.dtd">\n{rest_of_xml}'


def render_xmltv(
    programs: "list[ProgramData]",
    *,
    now: datetime | None = None,
) -> str:
    """Render Programs into an XMLTV Guide string, omitting stale programmes and orphan channels."""
    now_ny = (
        (now.astimezone(NY_TZ) if now.tzinfo else now.replace(tzinfo=NY_TZ))
        if now is not None
        else datetime.now(NY_TZ)
    )
    cutoff = now_ny - timedelta(days=1)

    deduped: dict[tuple[str, datetime], ProgramData] = {}
    for prog in programs:
        deduped[(prog.channel_id, prog.start_time)] = prog

    active_programs = sorted(
        (p for p in deduped.values() if p.start_time >= cutoff),
        key=lambda x: (x.channel_id, x.start_time),
    )

    active_channels: dict[str, str] = {}
    for prog in active_programs:
        if prog.channel_id not in active_channels:
            active_channels[prog.channel_id] = prog.channel_name

    tv_elem = ET.Element("tv", {"generator-info-name": "Telegram2EPG"})

    for ch_id, ch_name in sorted(active_channels.items()):
        ch_elem = ET.SubElement(tv_elem, "channel", {"id": ch_id})
        ET.SubElement(ch_elem, "display-name").text = ch_name

    for i, prog in enumerate(active_programs):
        default_duration = _get_default_duration(prog.sport)

        stop_time = prog.stop_time
        if stop_time is None:
            next_prog_start = next(
                (
                    p.start_time
                    for p in active_programs[i + 1 :]
                    if p.channel_id == prog.channel_id
                ),
                None,
            )
            stop_time = next_prog_start or (prog.start_time + default_duration)

        if stop_time <= prog.start_time:
            stop_time = prog.start_time + default_duration

        prog_elem = ET.SubElement(
            tv_elem,
            "programme",
            {
                "start": _format_xmltv_datetime(prog.start_time),
                "stop": _format_xmltv_datetime(stop_time),
                "channel": prog.channel_id,
            },
        )
        ET.SubElement(prog_elem, "title").text = prog.title
        ET.SubElement(prog_elem, "desc").text = prog.desc or prog.title
        if prog.icon_url:
            ET.SubElement(prog_elem, "icon", {"src": prog.icon_url})

    return _prettify_xml(tv_elem)


def write_epg(
    programs: "list[ProgramData]",
    output_path: str | Path,
    *,
    now: datetime | None = None,
) -> str:
    """Render the XMLTV Guide and write both .xml and .xml.gz from in-memory bytes."""
    logger.info("Generating new EPG XML...")
    xml_output = render_xmltv(programs, now=now)
    xml_bytes = xml_output.encode("utf-8")

    out = Path(output_path)
    out.write_bytes(xml_bytes)
    logger.info("Local EPG updated at %s", out)

    gz_out = Path(f"{out}.gz")
    try:
        with gzip.open(gz_out, "wb") as f_out:
            f_out.write(xml_bytes)
        logger.info("Gzipped EPG updated at %s", gz_out)
    except Exception as e:
        logger.warning("Failed to create gzipped EPG: %s", e)

    return xml_output


__all__ = ["DEFAULT_SPORT_DURATIONS", "render_xmltv", "write_epg"]
