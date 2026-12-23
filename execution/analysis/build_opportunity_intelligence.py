"""
Adds the per-theme analysis to the scored clusters.

Reads .tmp/opportunity_scored.json, writes .tmp/opportunity_intelligence.json.
"""
import json

from execution.analysis import (topic_answer_gap, topic_competitive_landscape, topic_intent_analysis,
                                topic_performance_gap)
from execution.utils import paths


def analyse(cluster, search_signals):
    return {
        "intent": topic_intent_analysis.run(cluster),
        "answer_gap": topic_answer_gap.run(cluster),
        "competitive_landscape": topic_competitive_landscape.run(cluster),
        "performance_gap": topic_performance_gap.run(cluster, search_signals),
    }


def run():
    clusters = json.loads(paths.SCORED_PATH.read_text(encoding="utf-8"))
    search_signals = topic_performance_gap.load_search_signals()
    enriched = [{**c, "analysis": analyse(c, search_signals)} for c in clusters]
    paths.INTELLIGENCE_PATH.write_text(json.dumps(enriched, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  analysed {len(enriched)} clusters")


if __name__ == "__main__":
    run()
