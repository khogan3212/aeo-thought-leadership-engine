"""Where things live. AEO_OUT moves every generated file, which the tests use."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = BASE_DIR / "config"
CONTEXT_DIR = BASE_DIR / "context"
SAMPLES_DIR = BASE_DIR / "samples" / "raw"

OUT_DIR = Path(os.getenv("AEO_OUT") or BASE_DIR)
TMP_DIR = OUT_DIR / ".tmp"
DATA_DIR = OUT_DIR / ".data"
DIST_DIR = OUT_DIR / "dist"

SIGNALS_RAW_PATH = TMP_DIR / "signals_raw.jsonl"
CLUSTERS_PATH = TMP_DIR / "opportunity_clusters.json"
SCORED_PATH = TMP_DIR / "opportunity_scored.json"
INTELLIGENCE_PATH = TMP_DIR / "opportunity_intelligence.json"
RANKED_PATH = TMP_DIR / "opportunity_ranked.json"
SNAPSHOT_PATH = TMP_DIR / "ai_visibility_snapshot.json"
PARAPHRASES_PATH = TMP_DIR / "call_paraphrases.json"
DRAFTS_PATH = TMP_DIR / "drafts.json"
PROMPT_RUNS_PATH = TMP_DIR / "prompt_test_runs.json"

# A run builds everything in STAGE_DIR. Files reach dist/ only after the checks pass.
STAGE_DIR = TMP_DIR / "stage"
CONTENT_PATH = STAGE_DIR / "content.json"
INTEL_PATH = STAGE_DIR / "intel.json"
VOICES_PATH = STAGE_DIR / "voices.json"
PAGE_PATH = STAGE_DIR / "review.html"
PUBLISHED = (CONTENT_PATH, INTEL_PATH, VOICES_PATH, PAGE_PATH)


def ensure_dirs():
    for d in (TMP_DIR, STAGE_DIR, DATA_DIR, DIST_DIR):
        d.mkdir(parents=True, exist_ok=True)
