"""
Final ranking. Reads .tmp/opportunity_intelligence.json, writes .tmp/opportunity_ranked.json.

Adds the analysis results to the base score, rewards variety of sources, and takes points away for
crowded topics and for themes that only our own customer calls mention.
"""
import json

from execution.scoring.base_score import normalize
from execution.utils import paths
from execution.utils.settings import config
from execution.utils.textmatch import matches


def strategic_alignment_score(text):
    terms = config("scoring")["strategic_terms"]
    return normalize(sum(1 for t in terms if matches(text, [t])), len(terms))


def compute_final_score(cluster):
    cfg, analysis = config("scoring"), cluster["analysis"]
    values = {
        "base": cluster["base_score"],
        "answer_gap": analysis["answer_gap"]["answer_gap_score"],
        "performance_gap": analysis["performance_gap"]["visibility_gap_score"],
        "intent": analysis["intent"]["decision_ratio"],
        "strategic": strategic_alignment_score(cluster["representative_text"]),
        "source_diversity": normalize(len(cluster["source_distribution"]), cfg["final_source_max"]),
        "signal_type_diversity": normalize(len(cluster["signal_type_distribution"]), cfg["final_type_max"]),
    }
    breakdown = {k: round(values[k] * w, 4) for k, w in cfg["final_weights"].items()}
    crowding = analysis["competitive_landscape"]["competitive_density"] * cfg["competition_penalty"]
    internal_ratio = cluster["internal_count"] / max(cluster["total_signals"], 1)
    internal = cfg["internal_penalty"] if internal_ratio > cfg["internal_ratio_threshold"] else 0
    breakdown |= {"competition_penalty": round(-crowding, 4), "internal_penalty": -internal}
    raw = sum(values[k] * w for k, w in cfg["final_weights"].items()) - crowding - internal
    return round(max(raw, 0), 4), breakdown


def rank(clusters):
    ranked = []
    for c in clusters:
        final, breakdown = compute_final_score(c)
        ranked.append({**c, "final_score": final, "final_score_breakdown": breakdown})
    return sorted(ranked, key=lambda c: (-c["final_score"], c["cluster_id"]))


def run():
    ranked = rank(json.loads(paths.INTELLIGENCE_PATH.read_text(encoding="utf-8")))
    paths.RANKED_PATH.write_text(json.dumps(ranked, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  ranked {len(ranked)} clusters")


if __name__ == "__main__":
    run()
