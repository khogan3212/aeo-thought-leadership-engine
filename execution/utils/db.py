"""
Signal storage layer (SQLite: a single local file, no server or account).

Backed by .data/aeo.db for live runs and .data/sample.db for sample runs, so invented
and real signals never mix. AEO_DB_URL moves the live store to any SQLAlchemy URL. A sample run ignores
it, because a sample run empties its store first.

- insert_signals(): upsert by signal_id
- get_signals(): read with optional source and recency filters
- stored_dates(source_name): what is already stored, so connectors can skip it
- export_signals_jsonl(): dump the current window to .tmp/signals_raw.jsonl
"""
import json
import os
from datetime import timedelta
from typing import Optional

from sqlalchemy import create_engine, text

from execution.utils import paths
from execution.utils.settings import as_of, live_sources, window_days

SIGNALS_DDL = [
    """
    CREATE TABLE IF NOT EXISTS signals (
        signal_id       TEXT PRIMARY KEY,
        signal_type     TEXT NOT NULL,
        content         TEXT NOT NULL,
        source_type     TEXT NOT NULL,
        source_name     TEXT NOT NULL,
        date            TEXT NOT NULL,
        url             TEXT,
        weight          REAL,
        metadata        TEXT DEFAULT '{}',
        ingested_at     TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_signals_date ON signals (date)",
    "CREATE INDEX IF NOT EXISTS idx_signals_source_date ON signals (source_name, date)",
]

# A signal seen again keeps its id and takes the newer date, weight and numbers. Without this
# a search query that is still being typed would age out of the window from its first sighting.
_UPSERT_SQL = text("""
    INSERT INTO signals (signal_id, signal_type, content, source_type, source_name, date, url, weight, metadata)
    VALUES (:signal_id, :signal_type, :content, :source_type, :source_name, :date, :url, :weight, :metadata)
    ON CONFLICT (signal_id) DO UPDATE SET
        date = excluded.date, weight = excluded.weight, metadata = excluded.metadata,
        content = excluded.content, url = excluded.url
    WHERE excluded.date >= signals.date
""")

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        live = bool(live_sources())
        url = os.getenv("AEO_DB_URL") if live else None
        if not url:
            paths.ensure_dirs()
            url = f"sqlite:///{paths.DATA_DIR / ('aeo.db' if live else 'sample.db')}"
        _engine = create_engine(url)
        with _engine.begin() as conn:
            for stmt in SIGNALS_DDL:
                conn.execute(text(stmt))
    return _engine


def reset_signals():
    """Empty the sample store, so edits to the samples take effect. Refuses to touch live signals."""
    if live_sources():
        raise RuntimeError("reset_signals is only for sample runs")
    with get_engine().begin() as conn:
        conn.execute(text("DELETE FROM signals"))


def _signal_to_row(signal: dict) -> dict:
    return {
        "signal_id": signal["signal_id"],
        "signal_type": signal["signal_type"],
        "content": signal["content"],
        "source_type": signal["source_type"],
        "source_name": signal["source_name"],
        "date": signal["date"],
        "url": signal.get("url"),
        "weight": signal.get("weight"),
        "metadata": json.dumps(signal.get("metadata") or {}, default=str, sort_keys=True),
    }


def insert_signals(signals: list) -> int:
    """Upsert normalised signals. Returns the number of rows sent, repeats included."""
    rows = [_signal_to_row(s) for s in signals]
    if rows:
        with get_engine().begin() as conn:
            conn.execute(_UPSERT_SQL, rows)
    return len(rows)


def get_signals(source_name: Optional[str] = None, days: Optional[int] = None) -> list:
    """Signals in a fixed order (newest first, then id), up to the run date."""
    conditions, params = ["date <= :today"], {"today": as_of().isoformat()}
    if source_name:
        conditions.append("source_name = :source_name")
        params["source_name"] = source_name
    if days:
        conditions.append("date >= :cutoff")
        params["cutoff"] = (as_of() - timedelta(days=days)).isoformat()
    with get_engine().connect() as conn:
        rows = conn.execute(text(f"""
            SELECT signal_id, signal_type, content, source_type, source_name, date, url, weight, metadata
            FROM signals WHERE {' AND '.join(conditions)}
            ORDER BY date DESC, signal_id
        """), params).fetchall()
    return [{
        "signal_id": r[0], "signal_type": r[1], "content": r[2], "source_type": r[3], "source_name": r[4],
        "date": r[5], "url": r[6], "weight": r[7], "metadata": json.loads(r[8] or "{}"),
    } for r in rows]


def stored_dates(source_name: str) -> dict:
    """{signal_id: date} for a source."""
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT signal_id, date FROM signals WHERE source_name = :s"), {"s": source_name})
        return {r[0]: r[1] for r in rows}


def get_signal_count() -> int:
    with get_engine().connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM signals")).scalar()


def export_signals_jsonl(days: Optional[int] = None) -> int:
    """Write the current window for the clustering step."""
    days = days or window_days()
    paths.ensure_dirs()
    signals = get_signals(days=days)
    with open(paths.SIGNALS_RAW_PATH, "w", encoding="utf-8") as f:
        for s in signals:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    return len(signals)
