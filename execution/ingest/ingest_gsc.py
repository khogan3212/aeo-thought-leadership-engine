"""
Google Search Console ingestion (OAuth), aggregated to one signal per query.

Live only when AEO_LIVE_SOURCES includes "gsc"; otherwise samples/raw/gsc.json stands in for the
API response. Needs: GSC_PROPERTY and GOOGLE_OAUTH_CLIENT_PATH (or GSC_TOKEN_JSON on a server).
"""
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from execution.ingest.common import is_live, sample_json, sha256_id, window_start
from execution.normalize.normalize_signal_schema import normalize_signal
from execution.utils.db import insert_signals
from execution.utils.settings import as_of, config
from execution.utils.textmatch import is_question

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def log(msg: str):
    print(f"[ingest_gsc] {msg}")


def load_oauth_creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    token_path = Path(os.getenv("GOOGLE_OAUTH_TOKEN_PATH") or "credentials/token.json")
    token_json = os.getenv("GSC_TOKEN_JSON")
    creds = None
    if token_json:
        creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
    elif token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if token_json:
            raise RuntimeError("GSC_TOKEN_JSON is set but the token is not valid")
        client_path = os.getenv("GOOGLE_OAUTH_CLIENT_PATH")
        if not client_path:
            raise RuntimeError("Set GOOGLE_OAUTH_CLIENT_PATH or GSC_TOKEN_JSON")
        creds = InstalledAppFlow.from_client_secrets_file(client_path, SCOPES).run_local_server(port=0)
    if not token_json:
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")
        token_path.chmod(0o600)
    return creds


def fetch_rows(service, site: str, start: str, end: str):
    """Every row, a page at a time, up to max_rows."""
    cfg, rows = config("sources")["gsc"], []
    while len(rows) < cfg["max_rows"]:
        body = {"startDate": start, "endDate": end, "dimensions": ["query", "page", "country", "device"],
                "rowLimit": min(cfg["row_limit"], cfg["max_rows"] - len(rows)), "startRow": len(rows)}
        page = service.searchanalytics().query(siteUrl=site, body=body).execute().get("rows", [])
        if not page:
            return rows
        rows += page
    print(f"[warn] gsc: stopped at {len(rows)} rows, so some queries may be missing. "
          "Raise gsc.max_rows in config/sources.json to read more")
    return rows


def to_signals(rows, site: str, run_date: str):
    """Search Console rows -> one normalised signal per query, position weighted by impressions."""
    cfg = config("sources")["gsc"]
    brand = re.compile(config("competitors")["brand"]["pattern"], re.I)
    totals = defaultdict(lambda: {"clicks": 0, "impressions": 0, "position": 0.0,
                                  "pages": set(), "countries": set(), "devices": set()})
    for r in rows:
        query, page, country, device = r["keys"]
        query = query.strip()
        n_words = len(query.split())
        if len(query) < cfg["min_chars"] or n_words < cfg["min_words"] or (brand.search(query) and n_words <= 3):
            continue
        t, impressions = totals[query], r.get("impressions", 0)
        t["clicks"] += r.get("clicks", 0)
        t["impressions"] += impressions
        t["position"] += r.get("position", 0) * impressions
        t["pages"].add(page), t["countries"].add(country), t["devices"].add(device)

    signals = []
    for query, t in totals.items():
        if t["impressions"] < cfg["min_impressions"]:
            continue
        signals.append(normalize_signal({
            "signal_id": sha256_id(f"gsc::{site}::{query}"),
            "signal_type": "search_query",
            "content": query,
            "source_type": "search",
            "source_name": "gsc",
            "date": run_date,
            "weight": t["impressions"],
            "metadata": {
                "clicks": t["clicks"], "impressions": t["impressions"],
                "ctr": round(t["clicks"] / t["impressions"], 4),
                "avg_position": round(t["position"] / t["impressions"], 2),
                "pages": sorted(t["pages"]), "countries": sorted(t["countries"]), "devices": sorted(t["devices"]),
                "is_question": is_question(query), "is_branded": bool(brand.search(query)),
            },
        }))
    return signals


def run():
    end = as_of()
    if is_live("gsc"):
        from googleapiclient.discovery import build
        site = os.getenv("GSC_PROPERTY")
        if not site:
            raise RuntimeError("Set GSC_PROPERTY")
        rows = fetch_rows(build("searchconsole", "v1", credentials=load_oauth_creds()),
                          site, window_start().isoformat(), end.isoformat())
    else:
        site, rows = "sc-domain:northwind.example", sample_json("gsc.json")["rows"]
    written = insert_signals(to_signals(rows, site, end.isoformat()))
    log(f"Signals written: {written} (from {len(rows)} rows)")
    return written


if __name__ == "__main__":
    run()
