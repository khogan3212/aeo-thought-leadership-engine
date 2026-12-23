"""The live connectors, against saved invented responses. No request leaves the machine."""
import json
from datetime import date
from pathlib import Path

import pytest

from execution.ingest import common, ingest_gsc, ingest_podcasts, ingest_reddit, ingest_samples
from execution.utils import settings

FIXTURES = Path(__file__).parent / "fixtures"
SINCE = date(2025, 5, 1)


class Response:
    def __init__(self, payload=None, status=200, headers=None, content=b""):
        self.payload, self.status_code, self.headers, self.content = payload, status, headers or {}, content

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.exceptions.HTTPError(str(self.status_code))


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def test_connectors_are_off_by_default():
    assert settings.live_sources() == []


def test_live_sources_refuses_a_source_without_a_connector(monkeypatch):
    monkeypatch.setenv("AEO_LIVE_SOURCES", "reddit, Calls")
    with pytest.raises(SystemExit, match="calls"):
        settings.live_sources()


def test_reddit_keeps_questions_on_topic_in_the_window():
    out = ingest_reddit.to_signals([fixture("reddit_search.json")], SINCE)
    assert [s["content"] for s in out] == ["How do you run a stocktake at night?", "Is there a trick"]
    assert out[0]["date"] == "2025-05-28"  # the day it was posted
    assert "invented_user" not in json.dumps(out)


def test_reddit_live_path_signs_in_then_searches(monkeypatch):
    calls = []

    def request(method, url, **kw):
        calls.append((method, url, kw))
        return Response({"access_token": "t0"}) if method == "POST" else Response(fixture("reddit_search.json"))
    monkeypatch.setattr("requests.request", request)
    for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT"):
        monkeypatch.setenv(k, k.lower())
    listings = ingest_reddit.fetch_listings(sleep=lambda s: None)
    assert calls[0][2]["auth"] == ("reddit_client_id", "reddit_client_secret")
    assert calls[1][1] == ingest_reddit.SEARCH_URL and calls[1][2]["headers"]["Authorization"] == "bearer t0"
    assert len(listings) == len(calls) - 1 == len(settings.config("sources")["reddit"]["keywords"])


def test_reddit_without_keys_says_which(monkeypatch):
    with pytest.raises(RuntimeError, match="REDDIT_CLIENT_ID"):
        ingest_reddit.fetch_listings()


def test_reddit_waits_when_rate_limited_and_then_gives_up(monkeypatch):
    waits = []
    replies = iter([Response(status=429, headers={"retry-after": "7"}), Response(status=429), Response({"ok": 1})])
    monkeypatch.setattr("requests.request", lambda *a, **k: next(replies))
    assert ingest_reddit.safe_request("GET", "https://example.com", sleep=waits.append).json() == {"ok": 1}
    assert waits == [7, 2]
    monkeypatch.setattr("requests.request", lambda *a, **k: Response(status=429))
    with pytest.raises(RuntimeError, match="rate limited"):
        ingest_reddit.safe_request("GET", "https://example.com", sleep=lambda s: None)


def test_gsc_merges_rows_per_query_and_weights_position():
    def row(query, device, impressions, position, clicks=1):
        return {"keys": [query, "/p", "gbr", device], "clicks": clicks, "impressions": impressions, "position": position}
    rows = [row("how to count stock", "MOBILE", 30, 10), row("how to count stock", "DESKTOP", 10, 30),
            row("count", "MOBILE", 500, 1), row("northwind login", "MOBILE", 500, 1), row("rarely seen query", "MOBILE", 2, 9)]
    out = ingest_gsc.to_signals(rows, "site", "2025-06-02")
    assert [s["content"] for s in out] == ["how to count stock"]
    meta = out[0]["metadata"]
    assert (out[0]["weight"], meta["avg_position"], meta["ctr"]) == (40, 15.0, 0.05)
    assert meta["devices"] == ["DESKTOP", "MOBILE"] and meta["is_question"]


def test_gsc_sends_the_expected_query():
    sent = {}

    class Service:
        def searchanalytics(self): return self
        def query(self, **kw): sent.update(kw); return self
        def execute(self): return {}
    assert ingest_gsc.fetch_rows(Service(), "sc-domain:example.com", "2025-05-01", "2025-06-02") == []
    assert sent["siteUrl"] == "sc-domain:example.com" and sent["body"]["dimensions"][0] == "query"


def test_podcast_feed_and_search_become_signals():
    episodes = ingest_podcasts.parse_rss((FIXTURES / "feed.xml").read_bytes(), "Test feed", SINCE)
    episodes += ingest_podcasts.parse_itunes(fixture("itunes_search.json"), SINCE)
    assert [e["title"] for e in episodes] == ["Shelf life, explained", "Running a warehouse in the rain"]
    out = ingest_podcasts.to_signals(episodes + episodes)
    assert len(out) == 2  # repeats are dropped
    assert out[0]["content"] == "Shelf life, explained. Why Osterhaul & others count days ."
    assert out[0]["metadata"]["competitor_mentions"] == ["Osterhaul"]


def test_one_dead_podcast_source_does_not_stop_the_rest(monkeypatch):
    def get(url, params=None, timeout=0):
        return Response(fixture("itunes_search.json")) if params["term"].startswith("cold") else Response(status=503)
    monkeypatch.setattr("requests.get", get)
    assert len(ingest_podcasts.fetch_episodes(SINCE)) == 1


def test_a_broken_feed_is_skipped():
    assert ingest_podcasts.parse_rss("<rss><channel>", "Broken", SINCE) == []


def test_call_signals_carry_no_identity():
    out = ingest_samples.call_signal({"call_id": "x9", "line": 2, "title": "First conversation", "excerpt": "How?",
                                      "held_on": "2025-05-20", "speaker": "A Person", "company": "A Company"})
    assert "Person" not in json.dumps(out) and "Company" not in json.dumps(out)


def test_window_starts_a_day_before_the_last_live_signal(monkeypatch):
    monkeypatch.setenv("AEO_LIVE_SOURCES", "reddit")
    monkeypatch.setenv("AEO_AS_OF", "2025-06-02")
    monkeypatch.setattr(common, "get_latest_date", lambda source: "2025-05-30")
    assert common.window_start("reddit") == date(2025, 5, 29)
    monkeypatch.setattr(common, "get_latest_date", lambda source: None)
    assert common.window_start("reddit") == date(2025, 4, 28)
