#!/usr/bin/env python3
"""Whole-plan consistency audit (read-only; prints problems, exits 1 if there are any).

Checks that every figure, label and link agrees everywhere it appears:
  theme      each article's pillar is the pillar its theme supports
  arcs       one article per leader per chapter, chapters in order, dates in order
  stats      the brief's numbers match the theme
  evidence   buyer questions are real public signals in the theme; signal keys exist
  guardrails no run of seven words from a customer call in any article field; company figures are in business_overview.md
  content    no two articles share a title
  market     each headline figure is backed by one of its cited facts"""
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from match_article_signals import key  # noqa: E402

from execution.utils import paths  # noqa: E402
from execution.utils.settings import config  # noqa: E402
from execution.utils.textmatch import clean, numbers_in  # noqa: E402

RUN = 7  # this many words in a row from a call counts as quoting it


def word_runs(text):
    w = [x.strip("'") for x in re.findall(r"[a-z']+", clean(text))]
    w = [x for x in w if x]
    return {" ".join(w[i:i + RUN]) for i in range(len(w) - RUN + 1)}


def strings(node):
    """Every piece of text inside a nested record."""
    if isinstance(node, str):
        return [node]
    children = node.values() if isinstance(node, dict) else node if isinstance(node, (list, tuple)) else []
    return [s for child in children for s in strings(child)]


def audit(content, intel, call_texts, foundation):
    probs = defaultdict(list)
    topics, plays = content["topics"], content["topics"] + content["archive"]
    names = {ld["slug"]: ld["name"].split()[0] for ld in config("leaders")["leaders"]}

    chapters = defaultdict(list)
    for t in sorted(plays, key=lambda t: t["date"]):
        chapters[t["exec"]].append(t["arc_step"])
        if f"Chapter {t['arc_step']} of {names.get(t['exec'])}'s arc" not in t["fit"]:
            probs["arcs"].append(f"{t['id']}: the fit line does not match the leader and chapter")
    for slug, steps in chapters.items():
        if steps != list(range(1, len(steps) + 1)):
            probs["arcs"].append(f"{slug}: chapters run {steps} by date")

    spoken = set().union(*map(word_runs, call_texts)) if call_texts else set()
    for t in topics:
        tid, c = t["id"], intel.get(t["cid"]) if t["cid"] else None
        if t["cid"] and not c:
            probs["theme"].append(f"{tid}: theme {t['cid']} is not in intel.json")
        if c:
            if c["pillar"] != t["pillar"]:
                probs["theme"].append(f"{tid}: filed under pillar {t['pillar']}, its theme supports {c['pillar']}")
            stats = [s["v"] for s in t["brief"]["stats"]]
            if stats[:2] != [str(c["total"]), str(c["answer_gap"]["total_questions"])]:
                probs["stats"].append(f"{tid}: brief says {stats[:2]}, the theme has "
                                      f"{c['total']} signals and {c['answer_gap']['total_questions']} questions")
            public = " ".join(s["full"] for s in c["signals"] if s["src"] != "calls").lower()
            for q in t["brief"]["asks"]:
                if q.lower() not in public:
                    probs["evidence"].append(f"{tid}: buyer question not found in the theme's public signals: {q}")
            keys = {key(s) for s in c["signals"]}
            if lost := [k for k in t.get("signal_keys") or [] if k not in keys]:
                probs["evidence"].append(f"{tid}: {len(lost)} signal keys are not in the theme")
            if not t.get("signal_keys"):
                probs["evidence"].append(f"{tid}: no signals picked for the article")
        if hit := sorted(set().union(*map(word_runs, strings(t))) & spoken):
            probs["guardrails"].append(f"{tid}: wording matches a customer call: '{hit[0]}'")

    # The same check for everything else on the page.
    for cid, c in intel.items():
        shown = " ".join(s["full"] for s in c["signals"] if s["src"] == "calls")
        if word_runs(shown) & spoken:
            probs["guardrails"].append(f"theme {cid}: a call line repeats the customer's own words")
    for f in config("guardrails")["company_figures"]:
        if not re.search(re.escape(f["figure"]) + r"[^.\n]*" + re.escape(f["noun"]), foundation):
            probs["guardrails"].append(f"company figure '{f['figure']} {f['noun']}' is not in business_overview.md")
    for title, n in Counter(t["title"].strip().lower() for t in plays).items():
        if n > 1:
            probs["content"].append(f"{n} articles are called '{title}'")
    for sh in content["market"]["shifts"]:
        if not numbers_in(sh["stat"]["v"]) <= numbers_in(" ".join(c["fact"] for c in sh["cites"])):
            probs["market"].append(f"figure '{sh['stat']['v']}' ({sh['stat']['l']}) is not in its cited facts")
    return dict(probs)


def main():
    return 1 if problems() else 0


def problems():
    """Print and return every problem."""
    clusters = json.loads(paths.CLUSTERS_PATH.read_text(encoding="utf-8"))
    probs = audit(json.loads(paths.CONTENT_PATH.read_text(encoding="utf-8")),
                  json.loads(paths.INTEL_PATH.read_text(encoding="utf-8")),
                  [s["content"] for c in clusters for s in c["signals"] if s["source_name"] == "calls"],
                  (paths.CONTEXT_DIR / "business_overview.md").read_text(encoding="utf-8"))
    for area, msgs in probs.items():
        print(f"[fail] {area} ({len(msgs)})")
        for m in msgs:
            print("  -", m)
    if not probs:
        print("[ok]   audit: articles, themes, evidence and arcs agree")
    return [m for msgs in probs.values() for m in msgs]


if __name__ == "__main__":
    sys.exit(main())
