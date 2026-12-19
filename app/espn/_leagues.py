import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.parser import ProgramData

logger = logging.getLogger(__name__)

# Channel name substring -> (sport, league) for ESPN scoreboard.
# Order matters: more specific substrings must precede shorter ones (e.g. WNBA before NBA).
LEAGUE_MAP: tuple[tuple[str, tuple[str, str]], ...] = (
    # Soccer - English & UK
    ("PREMIER LEAGUE", ("soccer", "eng.1")),
    ("EPL", ("soccer", "eng.1")),
    ("CHAMPIONSHIP", ("soccer", "eng.2")),
    ("EFL", ("soccer", "eng.2")),
    ("LEAGUE ONE", ("soccer", "eng.3")),
    ("LEAGUE TWO", ("soccer", "eng.4")),
    ("NATIONAL LEAGUE", ("soccer", "eng.5")),
    ("FA CUP", ("soccer", "eng.fa")),
    ("CARABAO", ("soccer", "eng.league_cup")),
    ("SCOTTISH", ("soccer", "sco.1")),
    # Soccer - European Competitions
    ("CHAMPIONS LEAGUE", ("soccer", "uefa.champions")),
    ("UCL", ("soccer", "uefa.champions")),
    ("EUROPA LEAGUE", ("soccer", "uefa.europa")),
    ("CONFERENCE LEAGUE", ("soccer", "uefa.europa.conf")),
    ("NATIONS LEAGUE", ("soccer", "uefa.nations")),
    # Soccer - Top Continental Leagues & Cups
    ("LA LIGA", ("soccer", "esp.1")),
    ("COPA DEL REY", ("soccer", "esp.copa_del_rey")),
    ("SERIE A", ("soccer", "ita.1")),
    ("COPPA ITALIA", ("soccer", "ita.coppa_italia")),
    ("BUNDESLIGA", ("soccer", "ger.1")),
    ("DFB POKAL", ("soccer", "ger.dfb_pokal")),
    ("LIGUE 1", ("soccer", "fra.1")),
    ("MLS", ("soccer", "usa.1")),
    ("NWSL", ("soccer", "usa.nwsl")),
    ("WSL", ("soccer", "eng.w.1")),
    ("LIGA MX", ("soccer", "mex.1")),
    ("COPA LIBERTADORES", ("soccer", "conmebol.libertadores")),
    # American sports & College
    ("NFL", ("football", "nfl")),
    ("CFL", ("football", "cfl")),
    ("UFL", ("football", "ufl")),
    ("NCAAF", ("football", "college-football")),
    ("COLLEGE FOOTBALL", ("football", "college-football")),
    ("WNBA", ("basketball", "wnba")),
    ("NBA", ("basketball", "nba")),
    ("NCAAB", ("basketball", "mens-college-basketball")),
    ("WOMENS COLLEGE BASKETBALL", ("basketball", "womens-college-basketball")),
    ("COLLEGE BASKETBALL", ("basketball", "mens-college-basketball")),
    ("MLB", ("baseball", "mlb")),
    ("COLLEGE BASEBALL", ("baseball", "college-baseball")),
    ("NHL", ("hockey", "nhl")),
    # Australian Football
    ("AFL", ("australian-football", "afl")),
    ("AUSTRALIAN FOOTBALL", ("australian-football", "afl")),
    # Tennis
    ("ATP", ("tennis", "atp")),
    ("WTA", ("tennis", "wta")),
    ("TENNIS", ("tennis", "atp")),
    # Golf
    ("LPGA", ("golf", "lpga")),
    ("PGA", ("golf", "pga")),
    ("GOLF", ("golf", "pga")),
    # Combat sports
    ("UFC", ("mma", "ufc")),
    ("BELLATOR", ("mma", "bellator")),
    ("PFL", ("mma", "pfl")),
    ("MMA", ("mma", "ufc")),
    # Racing
    ("FORMULA 1", ("racing", "f1")),
    ("F1", ("racing", "f1")),
    ("NASCAR", ("racing", "nascar-premier")),
    ("INDYCAR", ("racing", "irl")),
)

GENERIC_CHANNEL_KEYWORDS: tuple[str, ...] = (
    "EVENT",
    "SPORT",
    "DAZN",
    "TNT",
    "SETANTA",
    "HBOMAX",
    "HBO MAX",
    "SN0",
    "SUPERSPORT",
    "BEIN",
    "STAN",
    "TSN",
    "FOXTEL",
    "OPTUS",
    "ESPN",
)

CORE_SPORTS_LEAGUES: tuple[tuple[str, str], ...] = (
    ("football", "nfl"),
    ("football", "college-football"),
    ("soccer", "eng.1"),
    ("soccer", "uefa.champions"),
    ("soccer", "esp.1"),
    ("soccer", "ita.1"),
    ("soccer", "ger.1"),
    ("baseball", "mlb"),
    ("basketball", "nba"),
    ("hockey", "nhl"),
    ("mma", "ufc"),
    ("tennis", "atp"),
    ("racing", "f1"),
)

TITLE_SPORT_HINTS: tuple[tuple[str, tuple[str, str]], ...] = (
    ("UFC", ("mma", "ufc")),
    ("BELLATOR", ("mma", "bellator")),
    ("PFL", ("mma", "pfl")),
    ("NFL", ("football", "nfl")),
    ("NCAAF", ("football", "college-football")),
    ("CFL", ("football", "cfl")),
    ("WNBA", ("basketball", "wnba")),
    ("NBA", ("basketball", "nba")),
    ("NCAAB", ("basketball", "mens-college-basketball")),
    ("MLB", ("baseball", "mlb")),
    ("NHL", ("hockey", "nhl")),
    ("MLS", ("soccer", "usa.1")),
    ("NASCAR", ("racing", "nascar-premier")),
    ("F1", ("racing", "f1")),
    ("INDYCAR", ("racing", "irl")),
    ("AFL", ("australian-football", "afl")),
    ("LPGA", ("golf", "lpga")),
    ("PGA", ("golf", "pga")),
    ("ATP", ("tennis", "atp")),
    ("WTA", ("tennis", "wta")),
)


def detect_leagues(programs: "list[ProgramData]") -> set[tuple[str, str]]:
    """Scan Programs and return the set of (sport, league) tuples to query."""
    leagues: set[tuple[str, str]] = set()
    has_generic_channels = False

    for prog in programs:
        channel_upper = prog.channel_name.upper()
        title_upper = prog.title.upper()

        matched = False
        for pattern, league_tuple in LEAGUE_MAP:
            if pattern in channel_upper:
                leagues.add(league_tuple)
                matched = True
                break

        for hint, league_tuple in TITLE_SPORT_HINTS:
            if hint in title_upper:
                leagues.add(league_tuple)
                matched = True
                break

        if not matched and any(kw in channel_upper for kw in GENERIC_CHANNEL_KEYWORDS):
            has_generic_channels = True

    if has_generic_channels:
        leagues.update(CORE_SPORTS_LEAGUES)

    logger.info("Detected %d ESPN league(s) to query: %s", len(leagues), leagues)
    return leagues
