#!/usr/bin/env python3
"""Test-run recommended AI prompts for themes with too few tracked prompts. Optional, needs a key.

Each prompt in config/recommended_prompts.json goes to Gemini with Google Search grounding (close to how
AI assistants answer today) RUNS times, and we count which brands each answer names. build_intel.py shows
the results as "test run", never as tracking. Prompts already tested are kept unless PROMPT_TEST_FORCE=1.

Writes .tmp/prompt_test_runs.json. There is no stand-in: without a key the prompts stay "suggested"."""
import json
import os
import pathlib
import sys
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils import gemini, paths  # noqa: E402
from execution.utils.settings import config  # noqa: E402
from execution.utils.textmatch import names_any  # noqa: E402

RUNS = int(os.getenv("PROMPT_TEST_RUNS", "3"))
MODEL = os.getenv("PROMPT_TEST_MODEL", "gemini-2.5-flash")


def count_brands(answers):
    """{brand: % of answers that name it}, for our brand and the configured competitors."""
    cfg = config("competitors")
    patterns = {b["name"]: b["pattern"] for b in [cfg["brand"], *cfg["competitors"]]}
    named = [names_any(a, patterns) for a in answers]
    return {b: round(100 * sum(b in n for n in named) / len(answers)) for b in patterns}


def summarise(theme, answers, day):
    shares = count_brands(answers)
    brand = shares.pop(config("competitors")["brand"]["name"])
    rivals = dict(sorted(((b, v) for b, v in shares.items() if v), key=lambda kv: (-kv[1], kv[0])))
    return {"theme": theme, "runs": len(answers), "model": MODEL, "grounded": "Google Search", "date": day,
            "brand_pct": brand, "competitors": rivals}


def main():
    if not gemini.available():
        sys.exit("GOOGLE_API_KEY is not set; cannot test-run prompts.")
    from google.genai import types
    paths.ensure_dirs()
    api = gemini.client()
    grounded = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0.7)
    path = paths.PROMPT_RUNS_PATH
    out = json.loads(path.read_text(encoding="utf-8")) if path.exists() and not os.getenv("PROMPT_TEST_FORCE") else {}
    for theme, prompts in config("recommended_prompts").items():
        for prompt in prompts if not theme.startswith("_") else []:
            if prompt in out:
                continue
            answers = [gemini.generate(prompt, models=(MODEL,), config=grounded, api=api) for _ in range(RUNS)]
            answers = [a for a in answers if a and a.strip()]
            if answers:
                out[prompt] = summarise(theme, answers, date.today().isoformat())
                path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
                print(f"  {out[prompt]['brand_pct']:3d}% | {prompt}")
    print(f"[ok]   {len(out)} prompts tested")


if __name__ == "__main__":
    main()
