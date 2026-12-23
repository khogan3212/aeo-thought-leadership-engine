"""
Reddit ingestion via Reddit OAuth (application-only / client_credentials).

Uses a confidential Reddit app to obtain an application-only bearer token, then queries the
authenticated search API. Live only when AEO_LIVE_SOURCES includes "reddit"; otherwise the same
parsing code reads samples/raw/reddit.json, which has the shape of Reddit's own response.

Needs: REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone
from itertools import chain, zip_longest
from typing import Any, Dict, List

from execution.ingest.common import is_live, next_batch, sample_json, sha256_id, window_start
from execution.utils.settings import config, window_days
from execution.utils.summarize import summarize_and_write
from execution.utils.textmatch import is_question, matches

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
SEARCH_URL = "https://oauth.reddit.com/search"
REQUEST_TIMEOUT = 30


def log(msg: str):
    print(f"[ingest_reddit] {msg}")


def infer_questions(text: str) -> List[str]:
    """Sentences that ask something, from posts that mention one of the configured keywords."""
    if not matches(text, config("sources")["reddit"]["keywords"]):
        return []
    sentences = (s.strip() for s in re.split(r"(?<=[.!?])\s+", text))
    return [s for s in sentences if s and is_question(s)]


def safe_request(method: str, url: str, attempts: int = 5, sleep=time.sleep, **kwargs):
    import requests
    last = "no attempt made"
    for attempt in range(attempts):
        try:
            resp = requests.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
        except requests.exceptions.RequestException as err:
            last = type(err).__name__
            log(f"Retry {attempt + 1} after {last}")
            sleep(2)
            continue
        if resp.status_code != 429:
            return resp
        last = "rate limited (429)"
        retry_after = str(resp.headers.get("retry-after", ""))
        sleep(max(int(retry_after) if retry_after.isdigit() else 2, 2))
    raise RuntimeError(f"Reddit request repeatedly failed: {last}")


def get_reddit_token(client_id: str, client_secret: str, user_agent: str) -> str:
    """Application-only bearer token via the client_credentials grant."""
    resp = safe_request("POST", TOKEN_URL, auth=(client_id, client_secret),
                        data={"grant_type": "client_credentials"}, headers={"User-Agent": user_agent})
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise RuntimeError("Reddit returned no access_token")
    return token


def fetch_listings(sleep=time.sleep) -> List[Dict[str, Any]]:
    """One search response per keyword."""
    creds = [os.getenv(k) for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT")]
    if not all(creds):
        raise RuntimeError("Set REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET and REDDIT_USER_AGENT")
    cfg = config("sources")["reddit"]
    headers = {"Authorization": f"bearer {get_reddit_token(*creds)}", "User-Agent": creds[2]}
    # Reddit only offers fixed periods. Take one that covers the window; to_signals drops what is older.
    period = next((t for days, t in ((30, "month"), (365, "year")) if window_days() <= days), "all")
    listings = []
    for keyword in cfg["keywords"]:
        resp = safe_request("GET", SEARCH_URL, headers=headers, params={
            "q": keyword, "sort": "new", "t": period, "limit": cfg["results_per_keyword"], "type": "link"})
        if resp.status_code != 200:
            log(f"  '{keyword}': search returned {resp.status_code}, skipping")
            continue
        listings.append(resp.json())
        posts = (listings[-1].get("data") or {}).get("children") or []
        dates = [float(p["data"]["created_utc"]) for p in posts if (p.get("data") or {}).get("created_utc")]
        if len(posts) >= cfg["results_per_keyword"] and dates and \
                datetime.fromtimestamp(min(dates), tz=timezone.utc).date() >= window_start():
            print(f"[warn] reddit: '{keyword}' may have more posts in the window than the {len(posts)} read. "
                  "Raise reddit.results_per_keyword in config/sources.json to get them")
        sleep(1)  # polite pacing
    return listings


def to_signals(listings: List[Dict[str, Any]], since) -> List[Dict[str, Any]]:
    """Reddit listing children -> one raw signal per question asked. Takes one post from each listing in
    turn, so a limit on the total cuts every keyword and not just the last ones."""
    per_listing, seen = [], set()
    for listing in listings:
        posts = []
        per_listing.append(posts)
        for child in (listing.get("data") or {}).get("children") or []:
            d = child.get("data") or {}
            if d.get("name") in seen or not d.get("created_utc"):
                continue
            seen.add(d.get("name"))
            posted = datetime.fromtimestamp(float(d["created_utc"]), tz=timezone.utc).date()
            if posted < since:
                continue
            signals = []
            posts.append(signals)
            for question in infer_questions(f"{d.get('title', '')} {d.get('selftext') or ''}"):
                signals.append({
                    "signal_id": sha256_id(f"reddit::{question}"),
                    "signal_type": "external_question",
                    "content": question,
                    "source_type": "community_forum",
                    "source_name": "reddit",
                    "date": posted.isoformat(),  # when it was asked, not when we read it
                    "url": f"https://www.reddit.com{d['permalink']}" if d.get("permalink") else d.get("url"),
                    "weight": d.get("score"),
                    # The author's name is not kept: nothing downstream needs it.
                    "metadata": {"subreddit": d.get("subreddit"), "title": d.get("title"),
                                 "post_score": d.get("score"), "comments": d.get("num_comments")},
                })
    turns = chain.from_iterable(zip_longest(*per_listing, fillvalue=[]))
    return list(chain.from_iterable(turns))


def run():
    listings = fetch_listings() if is_live("reddit") else [sample_json("reddit.json")]
    signals = next_batch(to_signals(listings, window_start()), "reddit", config("sources")["reddit"]["max_signals"])
    written = summarize_and_write(signals, "Reddit question")
    log(f"Signals written: {written}")
    return written


if __name__ == "__main__":
    run()
