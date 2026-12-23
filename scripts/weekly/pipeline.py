#!/usr/bin/env python3
"""Signals to ranked themes: ingest -> store -> export -> cluster -> score -> analyse -> rank.

With no settings it reads the invented signals in samples/raw. With AEO_LIVE_SOURCES set it runs only
those connectors, against a separate database. One source failing is fine; all of them failing is not.
Produces .tmp/opportunity_ranked.json. No LLM is needed."""
import importlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import build_intel  # noqa: E402
import cluster_claude  # noqa: E402
from execution.analysis import build_opportunity_intelligence  # noqa: E402
from execution.scoring import base_score, final_score  # noqa: E402
from execution.utils import paths  # noqa: E402
from execution.utils.db import export_signals_jsonl, get_signal_count, reset_signals  # noqa: E402
from execution.utils.settings import as_of, live_sources  # noqa: E402

CONNECTORS = {"gsc": "execution.ingest.ingest_gsc", "reddit": "execution.ingest.ingest_reddit",
              "podcasts": "execution.ingest.ingest_podcasts"}
SAMPLE_ONLY = {"samples": "execution.ingest.ingest_samples"}


def ingest():
    live = live_sources()
    modules = {n: CONNECTORS[n] for n in live} if live else {**CONNECTORS, **SAMPLE_ONLY}
    if not live:
        reset_signals()
    ok = 0
    for name, path in modules.items():
        try:
            importlib.import_module(path).run()
            ok += 1
        except Exception as err:  # keep going: the other sources are still useful
            print(f"[warn] {name}: {type(err).__name__}: {str(err)[:160]}")
            if not live:
                raise  # the samples are ours, so a failure there is a bug
    print(f"[ok]   ingestion: {ok}/{len(modules)} sources, run date {as_of()}, "
          f"{'live: ' + ', '.join(live) if live else 'sample data'}")
    if not ok:
        sys.exit("[fail] every source failed, nothing to plan from")


def main():
    paths.ensure_dirs()
    ingest()
    n = export_signals_jsonl()
    print(f"[ok]   export: {n} signals in the window, {get_signal_count()} in the store")
    if not n:
        sys.exit("[fail] no signals in the window")
    build_intel.build_snapshot()  # before scoring, which reads it for the AI-visibility gap
    print("[ok]   clusters")
    cluster_claude.main()
    print("[ok]   scoring")
    base_score.run()
    build_opportunity_intelligence.run()
    final_score.run()


if __name__ == "__main__":
    main()
