"""Helpers shared by the connectors."""
import hashlib
import json
from datetime import timedelta

from execution.utils.db import stored_dates
from execution.utils.paths import SAMPLES_DIR
from execution.utils.settings import as_of, live_sources, window_days


def sha256_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_live(source: str) -> bool:
    return source in live_sources()


def sample_text(name: str) -> str:
    return (SAMPLES_DIR / name).read_text(encoding="utf-8")


def sample_json(name: str):
    return json.loads(sample_text(name))


def window_start():
    """First day a run looks at."""
    return as_of() - timedelta(days=window_days())


def next_batch(signals, source: str, limit: int):
    """Up to `limit` signals that are not stored yet. The rest are not in this plan, and most will be out of
    the window by the next one, about four weeks later. So say so while the limit can still be raised."""
    stored = stored_dates(source)
    new = [s for s in signals if stored.get(s["signal_id"], "") < s["date"]]
    if len(new) > limit:
        print(f"[warn] {source}: {len(new) - limit} of {len(new)} new signals dropped by the limit of {limit}. "
              f"Raise {source}.max_signals in config/sources.json to keep them")
    return new[:limit]
