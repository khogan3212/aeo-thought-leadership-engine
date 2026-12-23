#!/usr/bin/env python3
"""Build the page's evidence file from the pipeline output. Deterministic, safe to re-run.

Reads  .tmp/opportunity_ranked.json, call paraphrases, prompt test runs and the AI-visibility rows
       in the signal store.
Writes intel.json                        -> per theme: scores, mixes, prompts, signals
       .tmp/ai_visibility_snapshot.json  -> latest reading per tracked prompt, with its theme"""
import json

from cluster_themes import UNMAPPED, assign
from execution.analysis.topic_answer_gap import original_text
from execution.utils import db, paths
from execution.utils.settings import config


def pct(x):
    return round(x * 100) if x is not None else None


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def build_snapshot():
    """Latest snapshot per tracked prompt."""
    latest = {}
    for s in db.get_signals("ai_visibility"):  # newest first
        latest.setdefault(s["content"], s["metadata"])
    snapshot = [{
        "prompt": prompt, "theme": assign(prompt, "gsc"), "window": m["window"], "answers": m["answers"],
        "platforms": len(m["platforms"]), "brand_pct": pct(m["brand_share"]),
        "competitors": {c["name"]: pct(c["share"]) for c in m["competitors"] if c["share"]},
        "branded": m["branded"],
    } for prompt, m in latest.items()]
    snapshot.sort(key=lambda r: (-r["answers"], r["prompt"]))
    paths.SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"[ok]   AI-visibility snapshot: {len(snapshot)} tracked prompts")
    return snapshot


def public_signal(s):
    text = original_text(s)
    return {"text": s["content"][:220], "full": text[:900], "src": s["source_name"], "date": s["date"],
            "url": s["url"] if (s["url"] or "").startswith("https://") else None}


def page_signals(signals, paraphrases):
    """(rows for the page, calls held back). Calls appear only as an anonymous line, equal lines merged."""
    rows, calls, withheld = [], {}, 0
    for s in signals:
        if s["source_name"] != "calls":
            rows.append(public_signal(s))
            continue
        line = paraphrases.get(s["signal_id"])
        if not line:
            withheld += 1
        elif line["text"] in calls:
            calls[line["text"]]["count"] += 1
        else:
            row = {"text": line["text"], "full": line["text"], "src": "calls", "date": s["date"],
                   "url": None, "kind": line["kind"], "count": 1}
            calls[line["text"]] = row
            rows.append(row)
    return rows, withheld


def prompts_for(theme, snapshot, recommended, test_runs):
    """Tracked prompts for a theme. With fewer than two, the recommended ones are added: as a "test run"
    when test_prompts.py has an answer, otherwise as "suggested"."""
    out = [{"prompt": p["prompt"], "status": "tracked", "brand": p["brand_pct"], "competitors": p["competitors"],
            "answers": p["answers"], "platforms": p["platforms"], "window": p["window"]}
           for p in snapshot if p["theme"] == theme and not p["branded"]]
    if len(out) < 2:
        for q in recommended.get(theme, []):
            run = test_runs.get(q)
            out.append({"prompt": q, "status": "test run" if run else "suggested",
                        "brand": run["brand_pct"] if run else None, "competitors": run["competitors"] if run else {},
                        "answers": run["runs"] if run else None, "platforms": 1 if run else None,
                        "window": f"{run['date']}..{run['date']}" if run else None})
    return out


def build_intel():
    paraphrases = load(paths.PARAPHRASES_PATH, {})
    test_runs, snapshot = load(paths.PROMPT_RUNS_PATH, {}), load(paths.SNAPSHOT_PATH, [])
    out = {}
    for c in json.loads(paths.RANKED_PATH.read_text(encoding="utf-8")):
        a, theme = c["analysis"], c["representative_text"]
        gap, comp, intent, perf = (a[k] for k in ("answer_gap", "competitive_landscape", "intent", "performance_gap"))
        rows, withheld = page_signals(c["signals"], paraphrases)
        out[c["cluster_id"]] = {
            "representative_text": theme,
            "supports": config("cluster_supports").get(theme, ""),
            "pillar": c["pillar"],
            "total": c["total_signals"],
            "sources": c["source_distribution"],
            "stages": intent["intent_distribution"],
            "stage": intent["dominant_buying_stage"],
            "final": pct(c["final_score"]),
            "breakdown": {k: pct(v) for k, v in c["score_breakdown"].items()},
            "answer_gap": {"score": pct(gap["answer_gap_score"]), "level": gap["gap_level"],
                           "total_questions": gap["total_questions"], "question_density": pct(gap["question_density"]),
                           "confusion_density": pct(gap["confusion_density"])},
            "competitive": {"density": pct(comp["competitive_density"]), "level": comp["competition_level"],
                            "landscape": comp["landscape"]},
            "performance": {"gap": pct(perf["visibility_gap_score"]), "level": perf["opportunity_level"],
                            "avg_position": perf["avg_position"], "impressions": perf["total_impressions"],
                            "queries": perf["total_matching_queries"], "borrowed": perf["borrowed"]},
            "prompts": prompts_for(theme, snapshot, config("recommended_prompts"), test_runs),
            "signals": rows,
            "withheld_calls": withheld,
        }
    paths.INTEL_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok]   intel.json: {len(out)} themes")
    return out


def unmapped_signals():
    """What the rules left out, so a reviewer can spot a miss. Calls are never listed here."""
    clusters = json.loads(paths.CLUSTERS_PATH.read_text(encoding="utf-8"))
    return [public_signal(s) for c in clusters if c["representative_text"] == UNMAPPED
            for s in c["signals"] if s["source_name"] != "calls"]


if __name__ == "__main__":
    build_intel()
