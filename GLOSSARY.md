# tele-epg

Turns Telegram sports schedule announcements into a localized, enriched XMLTV electronic program guide published to a GitHub Gist.

## Language

**Schedule Line**:
A single line of text from a Telegram message describing a channel, an event title, and a broadcast time.
_Avoid_: Feed line, raw row, listing string

**Program**:
A normalized broadcast entry with a channel identity, title, localized start time, optional stop time, and optional sports metadata.
_Avoid_: Event item, listing dict, show entry

**Scoreboard Enrichment**:
Cross-referencing parsed Programs against official ESPN scoreboard schedules to replace approximate times with exact start times and attach venue, broadcast, sport, and logo metadata.
_Avoid_: Lookup pass, API hydration, data augmentation

**XMLTV Guide**:
The formatted XMLTV document (and its compressed `.xml.gz` companion) containing active channels and ordered programmes for IPTV players.
_Avoid_: EPG dump, TV XML, guide file

**EPG Cycle**:
A single end-to-end execution that fetches Telegram messages, parses Schedule Lines into Programs, runs Scoreboard Enrichment, writes the XMLTV Guide, and publishes changes.
_Avoid_: Sync job, pipeline run, scrape loop

**Gist Publisher**:
The destination that publishes the XMLTV Guide to a GitHub Gist, skipping redundant uploads when the guide content is unchanged.
_Avoid_: Gist uploader, remote sink
