"""The one command, run as a person would run it."""
import json
import os
import subprocess
import sys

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
    assert snapshot(run_all(a)) == first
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
