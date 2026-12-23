"""Config files, the run date, and the switches between sample and live mode."""
import json
import os
from datetime import date, timedelta
from functools import lru_cache

from execution.utils.paths import BASE_DIR, CONFIG_DIR

LIVE_CAPABLE = ("gsc", "reddit", "podcasts")
SAMPLE_WEEK = "2025-06-02"  # the Monday the sample signals are written around

try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:  # python-dotenv only matters when there is a .env to read
    pass


@lru_cache(maxsize=None)
def config(name):
    """Read config/<name>.json once per run."""
    return json.loads((CONFIG_DIR / f"{name}.json").read_text(encoding="utf-8"))


def live_sources():
    wanted = [s.strip().lower() for s in os.getenv("AEO_LIVE_SOURCES", "").split(",") if s.strip()]
    unknown = [s for s in wanted if s not in LIVE_CAPABLE]
    if unknown:
        raise SystemExit(f"AEO_LIVE_SOURCES: no live connector for {', '.join(unknown)}. "
                         f"Choose from {', '.join(LIVE_CAPABLE)}.")
    return wanted


def as_of():
    """The run date. AEO_AS_OF wins; sample runs use the sample week; live runs use today."""
    raw = os.getenv("AEO_AS_OF")
    if raw:
        return date.fromisoformat(raw)
    return date.today() if live_sources() else date.fromisoformat(SAMPLE_WEEK)


def window_days():
    """How many days of signals a run looks at. SIGNAL_WINDOW_DAYS overrides config/sources.json."""
    return int(os.getenv("SIGNAL_WINDOW_DAYS") or config("sources")["window_days"])


def week_of(day):
    return day - timedelta(days=day.weekday())
