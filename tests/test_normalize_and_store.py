from datetime import date

import pytest
from conftest import signal

from execution.normalize.normalize_signal_schema import _coerce_date, normalize_signal
from execution.utils import db

RAW = {"signal_id": "a", "signal_type": "search_query", "content": " how to count ", "source_type": "search",
       "source_name": "gsc", "date": "2025-05-30T23:10:00Z"}


@pytest.mark.parametrize("value, expected", [
    ("2025-05-30", "2025-05-30"), ("2025-05-30T23:10:00+00:00", "2025-05-30"), (date(2025, 5, 1), "2025-05-01"),
    ("202505", "2025-05-01"), ("2025-W05", "2025-01-27"), ("2020-W53", "2020-12-28")])
def test_dates_become_iso_days(value, expected):
    assert _coerce_date(value) == expected


@pytest.mark.parametrize("value", ["", None, "202513", "2025-W60", "last week"])
def test_bad_dates_are_refused(value):
    with pytest.raises(ValueError):
        _coerce_date(value)


def test_normalize_fills_defaults_and_leaves_the_input_alone():
    before = dict(RAW)
    out = normalize_signal(RAW)
    assert (out["content"], out["date"], out["url"], out["metadata"]) == ("how to count", "2025-05-30", None, {})
    assert RAW == before


@pytest.mark.parametrize("change", [{"content": "  "}, {"metadata": ["x"]}])
def test_normalize_refuses_bad_signals(change):
    with pytest.raises(ValueError):
        normalize_signal({**RAW, **change})


def test_normalize_names_the_missing_field():
    with pytest.raises(ValueError, match="source_name"):
        normalize_signal({k: v for k, v in RAW.items() if k != "source_name"})


def test_store_refreshes_a_repeated_signal_and_ignores_an_older_copy():
    db.reset_signals()
    db.insert_signals([signal("q", day="2025-05-20", weight=5)])
    db.insert_signals([signal("q", day="2025-05-28", weight=9)])
    db.insert_signals([signal("q", day="2025-05-01", weight=1)])
    rows = db.get_signals()
    assert [(r["date"], r["weight"]) for r in rows] == [("2025-05-28", 9)]
    assert list(db.stored_dates("forums").values()) == ["2025-05-28"]


def test_a_sample_run_never_opens_a_database_you_supply(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mine.db'}"
    monkeypatch.setenv("AEO_DB_URL", url)
    monkeypatch.setattr(db, "_engine", None)
    assert "sample.db" in str(db.get_engine().url)

    monkeypatch.setenv("AEO_LIVE_SOURCES", "reddit")
    monkeypatch.setattr(db, "_engine", None)
    assert str(db.get_engine().url) == url
    with pytest.raises(RuntimeError, match="only for sample runs"):
        db.reset_signals()


def test_store_window_has_two_edges():
    db.reset_signals()
    db.insert_signals([signal("old", day="2025-04-01"), signal("in", day="2025-05-20"), signal("future", day="2025-07-01")])
    assert [r["content"] for r in db.get_signals(days=30)] == ["in"]
