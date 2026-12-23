#!/bin/bash
# One command for the whole run: signals -> themes -> scores -> articles -> checks -> review page.
# With no settings it uses the invented samples and makes no network calls.
# It stops at the first step that fails, and dist/ keeps the last run that passed.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi

for step in pipeline build_voices paraphrase_calls build_intel author_plan \
            match_article_prompts match_article_signals render; do
  "$PY" "scripts/weekly/$step.py"
done
