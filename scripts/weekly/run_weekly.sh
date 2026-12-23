#!/bin/bash
# One command for the whole run: signals -> themes -> scores -> articles -> checks -> review page.
# With no settings it uses the invented samples and makes no network calls.
# Safe to repeat: while the current plan is still running it says so and changes nothing.
# AEO_REPLACE_PLAN=1 writes this week's plan again.
# It stops at the first step that fails, and dist/ keeps the last run that passed.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi

code=0
"$PY" scripts/weekly/preflight.py || code=$?
if [ "$code" -eq 3 ]; then exit 0; elif [ "$code" -ne 0 ]; then exit "$code"; fi

for step in pipeline build_voices paraphrase_calls build_intel author_plan \
            match_article_prompts match_article_signals render; do
  "$PY" "scripts/weekly/$step.py"
done
