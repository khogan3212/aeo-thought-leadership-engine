"""Helpers shared by the connectors."""
import hashlib
import json
from datetime import date, timedelta

from execution.utils.db import get_latest_date
from execution.utils.paths import SAMPLES_DIR
from execution.utils.settings import as_of, config, live_sources


def sha256_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_live(source: str) -> bool:
    return source in live_sources()


def sample_text(name: str) -> str:
    return (SAMPLES_DIR / name).read_text(encoding="utf-8")


def sample_json(name: str):
    return json.loads(sample_text(name))


def window_start(source: str):
    """First day to fetch: the day before the last stored signal, or the whole window on a first run."""
    first = as_of() - timedelta(days=config("sources")["window_days"])
    latest = get_latest_date(source) if is_live(source) else None
    return max(first, date.fromisoformat(latest) - timedelta(days=1)) if latest else first
