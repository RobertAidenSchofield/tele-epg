# Telegram to EPG Generator (`tele-epg`)

A Python application that fetches sports **Schedule Lines** from a Telegram chat, parses them into localized **Programs**, runs **Scoreboard Enrichment** against ESPN's public scoreboard endpoints, generates a standard **XMLTV Guide** (`epg.xml` and `epg.xml.gz`), and publishes updates to a GitHub Gist for IPTV players (TiviMate, IPTV Smarters, Jellyfin, Plex, etc.).

## Features

- **Automated EPG Cycle**: Runs on a configurable interval (`UPDATE_INTERVAL_HOURS`) with automatic Telegram reconnection and an empty-guide guard so transient fetch issues never overwrite a live guide.
- **Multi-Format Schedule Line Parser**: Parses 13 Telegram schedule formats (US/UK/CA/AU/PPV, `NFL LIVE` TNF/SNF/MNF, bracketed `NCAAF`/`MLB`/`NBA [BG]`, `start:`/`stop:` ISO, parenthetical UTC ISO, `kick-off`, and time-only lines anchored to the Telegram message's post timestamp) normalized to `America/New_York`.
- **ESPN Scoreboard Enrichment**: Auto-detects leagues from channel names, titles, and generic multi-sport channels (`TNT Sports`, `DAZN`, `Setanta`, `SuperSport`, etc.) across 46+ verified leagues (NFL, CFB, NBA, WNBA, MLB, NHL, UFC/PFL/Bellator, Premier League, Champions League, La Liga, Serie A, Bundesliga, Ligue 1, MLS, F1, NASCAR, IndyCar, ATP/WTA, PGA/LPGA, AFL, and more). Uses fuzzy title matching (`rapidfuzz`) to replace approximate start times with exact kickoff times and attach rich `<desc>` metadata (league, venue, broadcast network) and team/league `<icon>` logos.
- **Sport-Specific Durations**: Infers realistic programme stop times when end times are omitted (Soccer: 2h, Basketball/Hockey/Tennis/Racing/AFL: 2.5h, Baseball: 2h 45m, Football/MMA/Boxing: 3.5h, Golf: 4h, fallback: 3h) and omits stale (>24h old) programmes and orphan `<channel>` tags.
- **XMLTV & Gzip Output**: Writes both `data/epg.xml` and compressed `data/epg.xml.gz` directly from memory.
- **Deduplicated GitHub Gist Publishing**: Uploads `epg.xml` to your GitHub Gist and skips redundant uploads when the SHA-256 content hash hasn't changed.
- **Dockerized**: Ready to build and run with Docker Compose.

## Prerequisites

- Docker & Docker Compose
- Python 3.11+ (for running helper scripts or tests locally)
- Telegram API credentials (`API_ID` and `API_HASH`) from [my.telegram.org](https://my.telegram.org)
- *(Optional)* A GitHub Personal Access Token with the `gist` scope and a target Gist ID

## Setup & Deployment

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/tele-epg.git
cd tele-epg
```

### 2. Configure `.env`

Copy the example environment file and fill in your credentials:

```bash
cp .env.example .env
```

Or run the interactive setup script:

```bash
python3 scripts/setup.py
```

### 3. Find Your Target Chat ID

If you don't already know your `TARGET_CHAT` ID, run the helper script:

```bash
python3 scripts/get_chat_id.py
```

It connects to Telegram and prints your recent chats with their IDs (e.g. `-1002002220719`). Paste the target ID into `TARGET_CHAT` in `.env`.

### 4. Build and Run with Docker Compose

```bash
docker-compose up --build -d
```

Watch the logs to verify parsing, ESPN enrichment, and Gist publishing:

```bash
docker-compose logs -f
```

## Configuration

All settings are loaded from environment variables (`.env` via `docker-compose.yml`):

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `API_ID` | Yes | — | Telegram application API ID. |
| `API_HASH` | Yes | — | Telegram application API hash. |
| `PHONE_NUMBER` | Yes | — | Phone number associated with your Telegram account. |
| `TARGET_CHAT` | Yes | — | Numeric chat/channel ID or `@username` to read messages from. |
| `UPDATE_INTERVAL_HOURS` | No | `3` | Hours between EPG Cycles. |
| `GITHUB_TOKEN` | No | `""` | GitHub Personal Access Token (`gist` scope) for Gist publishing. |
| `GIST_ID` | No | `""` | Target GitHub Gist ID for `epg.xml`. |
| `SESSION_FILE` | No | `/app/data/telegram_session` | Path to the persisted Telethon session file. |
| `EPG_OUTPUT_FILE` | No | `/app/data/epg.xml` | Output path for `epg.xml` (`.gz` is written alongside it). |

## Architecture & Project Structure

See [GLOSSARY.md](GLOSSARY.md) for the canonical domain vocabulary.

```text
tele-epg/
├── main.py                  # Thin async loop shell invoking run_epg_cycle
├── app/
│   ├── config.py            # Pure load_settings(env) -> Settings
│   ├── pipeline.py          # Single EPG Cycle orchestrator (fetch -> parse -> enrich -> write -> publish)
│   ├── telegram/
│   │   └── client.py        # EPGTelegramClient adapter (Telethon)
│   ├── parser/
│   │   ├── __init__.py      # Public interface: ProgramData, parse_line, parse_message
│   │   └── _formats.py      # Co-located Schedule Line regexes & time normalizers
│   ├── espn/
│   │   ├── __init__.py      # Public interface: ESPNEnricher, enrich_programs, ScoreboardAdapter
│   │   ├── _client.py       # HTTP scoreboard adapter, month-windowing, fallback & JSON parser
│   │   ├── _leagues.py      # 46+ league mappings & generic multi-sport channel detection
│   │   └── _matcher.py      # rapidfuzz title normalization & time-proximity matching
│   ├── epg/
│   │   └── __init__.py      # XMLTV Guide renderer (render_xmltv) & .xml/.xml.gz writer (write_epg)
│   └── output/
│       └── gist.py          # Stateful GistPublisher with SHA-256 deduplication
├── scripts/
│   ├── get_chat_id.py       # Interactive Telegram chat ID finder
│   └── setup.py             # Interactive .env setup helper
├── tests/                   # Interface-level pytest suite (in-memory adapters, no network calls)
├── data/                    # Volume-mounted output (epg.xml, epg.xml.gz, telegram_session.session)
├── GLOSSARY.md              # Project domain glossary
├── Dockerfile
└── docker-compose.yml
```

## Running Tests

Install dependencies and run the test suite locally:

```bash
pip3 install -r requirements.txt
python3 -m pytest tests/ -v
```
