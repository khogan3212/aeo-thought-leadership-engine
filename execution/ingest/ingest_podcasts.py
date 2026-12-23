"""
Podcast ingestion via RSS feeds and the iTunes Search API (both public, no key).

Live only when AEO_LIVE_SOURCES includes "podcasts"; otherwise samples/raw/podcasts.xml is parsed
by the same RSS code. Feeds, search queries and topic terms are in config/sources.json.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List

from execution.ingest.common import is_live, next_batch, sample_text, sha256_id, window_start
from execution.utils.settings import config
from execution.utils.summarize import summarize_and_write
from execution.utils.textmatch import matches, names_any

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"


def log(msg: str):
    print(f"[ingest_podcasts] {msg}")


def parse_date(value: str) -> date | None:
    """RFC 2822 (RSS pubDate) or ISO 8601 (iTunes), as a UTC date."""
    for parse in (parsedate_to_datetime, lambda v: datetime.fromisoformat(v.replace("Z", "+00:00"))):
        try:
            parsed = parse(value or "")
        except (TypeError, ValueError):
            continue
        return (parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed).date()
    return None


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def parse_rss(xml_text, feed_name: str, since: date) -> List[Dict]:
    try:
        channel = ET.fromstring(xml_text).find("channel")
    except ET.ParseError as err:
        log(f"  Could not parse {feed_name}: {err}")
        return []
    episodes = []
    for item in channel.findall("item") if channel is not None else []:
        published, title = parse_date(item.findtext("pubDate")), plain(item.findtext("title"))
        if title and published and published >= since:
            episodes.append({"title": title, "description": plain(item.findtext("description"))[:500],
                             "url": (item.findtext("link") or "").strip(), "date": published.isoformat(),
                             "podcast": feed_name, "found_by": "rss"})
    return episodes


def parse_itunes(payload: Dict, since: date) -> List[Dict]:
    episodes = []
    for item in payload.get("results") or []:
        published, title = parse_date(item.get("releaseDate")), plain(item.get("trackName"))
        if title and published and published >= since:
            episodes.append({"title": title, "description": plain(item.get("description"))[:500],
                             "url": item.get("trackViewUrl") or item.get("episodeUrl") or "",
                             "date": published.isoformat(), "podcast": item.get("collectionName") or "",
                             "found_by": "itunes"})
    return episodes


def fetch_episodes(since: date) -> List[Dict]:
    import requests
    cfg, episodes = config("sources")["podcasts"], []
    jobs = [(name, url, None) for name, url in cfg["feeds"].items()]
    jobs += [(q, ITUNES_SEARCH_URL, {"term": q, "media": "podcast", "entity": "podcastEpisode", "limit": 20})
             for q in cfg["queries"]]
    for name, url, params in jobs:
        try:
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            episodes += parse_itunes(resp.json(), since) if params else parse_rss(resp.content, name, since)
        except (requests.exceptions.RequestException, ValueError) as err:
            log(f"  '{name}' failed: {type(err).__name__}")  # one dead feed must not stop the rest
    return episodes


def to_signals(episodes: List[Dict]) -> List[Dict]:
    cfg = config("sources")["podcasts"]
    rivals = {c["name"]: c["pattern"] for c in config("competitors")["competitors"]}
    signals, seen = [], set()
    for ep in episodes:
        key = ep["url"] or ep["title"]
        combined = f"{ep['title']} {ep['description']}"
        if key in seen or not matches(combined, cfg["topics"]):
            continue
        seen.add(key)
        signals.append({
            "signal_id": sha256_id(f"podcast::{key}"),
            "signal_type": "podcast_episode",
            "content": f"{ep['title']}. {ep['description']}" if ep["description"] else ep["title"],
            "source_type": "podcast",
            "source_name": "podcasts",
            "date": ep["date"],
            "url": ep["url"] or None,
            "weight": 1.0,
            "metadata": {"podcast": ep["podcast"], "title": ep["title"], "found_by": ep["found_by"],
                         "competitor_mentions": names_any(combined, rivals)},
        })
    return signals


def run():
    since = window_start()
    episodes = fetch_episodes(since) if is_live("podcasts") else \
        parse_rss(sample_text("podcasts.xml"), "The Back Door (sample)", since)
    limit = config("sources")["podcasts"]["max_signals"]
    written = summarize_and_write(next_batch(to_signals(episodes), "podcasts", limit), "podcast episode description")
    log(f"Signals written: {written} (from {len(episodes)} recent episodes)")
    return written


if __name__ == "__main__":
    run()
