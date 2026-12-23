"""The one command, run as a person would run it."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys

import pytest
from conftest import ROOT


def run_all(out, ok=True, **env):
    r = subprocess.run(["bash", str(ROOT / "scripts/weekly/run_weekly.sh")], capture_output=True, text=True, cwd=str(out),
                       env={**os.environ, "AEO_OUT": str(out), "PYTHON": sys.executable, **env})
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return out if ok else r.stdout + r.stderr


def snapshot(out):
    return {p.name: p.read_bytes() for p in (out / "dist").iterdir()}


def test_second_run_is_identical_and_so_is_a_fresh_one(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    first = snapshot(run_all(a))
    assert set(first) == {"content.json", "intel.json", "voices.json", "review.html"}
    assert snapshot(run_all(a, AEO_REPLACE_PLAN="1")) == first
    assert snapshot(run_all(b, PYTHONHASHSEED="5")) == first


def test_next_month_moves_the_arcs_on_and_keeps_the_archive(tmp_path):
    run_all(tmp_path)
    run_all(tmp_path, AEO_AS_OF="2025-06-30", SIGNAL_WINDOW_DAYS="70")
    content = json.loads((tmp_path / "dist/content.json").read_text())
    assert {t["arc_step"] for t in content["archive"]} == {1, 2} and {t["arc_step"] for t in content["topics"]} == {3, 4}
    kept = snapshot(tmp_path)
    assert "every arc is finished" in run_all(tmp_path, ok=False, AEO_AS_OF="2025-07-28", SIGNAL_WINDOW_DAYS="99")
    assert "later plan" in run_all(tmp_path, ok=False)
    assert snapshot(tmp_path) == kept  # a failed run leaves the last good one in place


def test_a_second_run_in_the_week_leaves_reviewed_drafts_alone(tmp_path):
    published = run_all(tmp_path) / "dist" / "content.json"
    published.write_text(published.read_text().replace("Northwind", "Northwind Ltd"))  # stands for other drafts
    first = snapshot(tmp_path)
    assert snapshot(run_all(tmp_path)) == first
    assert snapshot(run_all(tmp_path, AEO_REPLACE_PLAN="1")) != first


REVIEW_JS = """
const html = require("fs").readFileSync(process.argv[1], "utf8");
const part = html.slice(html.indexOf('var STORE='), html.indexOf("function statusTag"));
const store = {}, localStorage = {getItem: k => store[k], setItem: (k, v) => { store[k] = v; }};
const open = draft => new Function("localStorage", "TOPIC", part + "return {review, setReview};")(
  localStorage, {a: {title: "T", draft}});
open("one").setReview("a", {status: "approved"});
console.log(open("one").review("a").status + "," + open("two").review("a").status);
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node to run the page's script")
def test_an_approval_does_not_move_to_new_text():
    page = ROOT / "scripts/weekly/review_template.html"
    r = subprocess.run(["node", "-e", REVIEW_JS, str(page)], capture_output=True, text=True)
    assert r.stdout.strip() == "approved,", r.stderr


def test_a_weekly_schedule_waits_for_the_current_plan(tmp_path):
    run_all(tmp_path)
    first = snapshot(tmp_path)
    (tmp_path / ".tmp" / "signals_raw.jsonl").unlink()
    for day in ("2025-06-09", "2025-06-16", "2025-06-23"):
        run_all(tmp_path, AEO_AS_OF=day)
        assert snapshot(tmp_path) == first
    assert not (tmp_path / ".tmp" / "signals_raw.jsonl").exists()  # it stopped before collecting anything


def test_the_window_setting_is_used_and_shown(tmp_path):
    run_all(tmp_path, SIGNAL_WINDOW_DAYS="70", AEO_AS_OF="2025-06-30")
    assert json.loads((tmp_path / "dist/content.json").read_text())["meta"]["window_days"] == 70
    rows = [json.loads(x) for x in (tmp_path / ".tmp/signals_raw.jsonl").read_text().splitlines()]
    assert min(r["date"] for r in rows if r["source_name"] == "reddit") < "2025-05-26"


def test_a_sample_run_leaves_a_supplied_database_alone(tmp_path):
    mine = tmp_path / "mine.db"
    with sqlite3.connect(mine) as conn:
        conn.execute("CREATE TABLE signals (signal_id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO signals VALUES ('real')")
    before = mine.read_bytes()
    run_all(tmp_path, AEO_DB_URL=f"sqlite:///{mine}")
    assert mine.read_bytes() == before


def test_live_may_replace_a_sample_plan_but_not_the_other_way_round(tmp_path, monkeypatch):
    import author_plan
    run_all(tmp_path)
    monkeypatch.setattr(author_plan.paths, "DIST_DIR", tmp_path / "dist")
    assert author_plan.previous_plan("2025-06-02", "live") == []
    published = tmp_path / "dist" / "content.json"
    published.write_text(published.read_text().replace('"mode": "sample"', '"mode": "live"'))
    assert "holds a live plan" in run_all(tmp_path, ok=False)


def test_settings_are_checked_before_anything_is_collected(tmp_path):
    out = run_all(tmp_path, ok=False, AUTHOR_BACKEND="claude")
    assert "ANTHROPIC_API_KEY" in out and "ingest" not in out


def test_call_wording_never_reaches_the_published_files(tmp_path):
    published = "\n".join(p.read_text() for p in (run_all(tmp_path) / "dist").iterdir())
    for call in json.loads((ROOT / "samples/raw/calls.json").read_text()):
        assert call["excerpt"][:60] not in published


def test_a_signal_cannot_break_out_of_the_page(monkeypatch):
    import build_app
    assert "<" not in build_app.embed({"text": "</script><script>alert(1)</script>"})


def test_samples_are_what_the_script_writes(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import make_samples
    monkeypatch.setattr(make_samples, "OUT", tmp_path)
    make_samples.rng.seed(7341)
    make_samples.reddit(), make_samples.gsc(), make_samples.podcasts(), make_samples.the_rest()
    raw = ROOT / "samples" / "raw"
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == {p.name: p.read_bytes() for p in raw.iterdir()}
