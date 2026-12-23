"""
How much room there is to rank higher in search for a theme.

Uses the theme's own Search Console queries. When it has none, borrows related queries from the whole
export, matched on the distinctive words in the theme's name.
"""
import json
import re

from execution.analysis.topic_answer_gap import level
from execution.utils import paths
from execution.utils.settings import config

FUNCTION_WORDS = set("a an and are as at be before by for from how in is it of on or out that the to what when "
                     "where which why with your you do does can past first match empty runs".split())


def position_gap(position, curve=None):
    """0 at the top of the results, 1 when buried, straight lines between the configured points."""
    curve = curve or config("scoring")["visibility_curve"]
    if position <= curve[0][0]:
        return curve[0][1]
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if position <= x1:
            return y0 + (position - x0) * (y1 - y0) / (x1 - x0)
    return curve[-1][1]


def _words(text):
    skip = FUNCTION_WORDS | set(config("scoring")["generic_words"])
    return [w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in skip]


def related_queries(topic, search_signals):
    """Queries that share a distinctive word with the theme name, best matches first."""
    topic_words = _words(topic)
    pairs = set(zip(topic_words, topic_words[1:]))
    scored = []
    for s in search_signals:
        words = _words(s["content"])
        shared = set(topic_words) & set(words)
        if shared:
            phrase_hits = len(pairs & set(zip(words, words[1:])))
            scored.append((len(shared) + 2 * phrase_hits, s))
    scored.sort(key=lambda x: (-x[0], x[1]["content"]))
    return [s for _, s in scored[:config("scoring")["related_query_limit"]]]


def load_search_signals():
    lines = paths.SIGNALS_RAW_PATH.read_text(encoding="utf-8").splitlines()
    return [s for s in map(json.loads, lines) if s["source_name"] == "gsc"]


def run(cluster: dict, search_signals=None) -> dict:
    own = [s for s in cluster["signals"] if s["source_name"] == "gsc"]
    queries = own or related_queries(cluster["representative_text"],
                                     load_search_signals() if search_signals is None else search_signals)
    # A query with no recorded position tells us nothing, so it is left out rather than read as rank 1.
    ranked = [(q["metadata"]["avg_position"], q["metadata"].get("impressions") or 1)
              for q in queries if q["metadata"].get("avg_position")]
    weight = sum(imp for _, imp in ranked)
    if not weight:
        return {"total_matching_queries": 0, "total_impressions": 0, "avg_position": None,
                "visibility_gap_score": 0, "opportunity_level": "low", "borrowed": False}
    gap = round(sum(position_gap(pos) * imp for pos, imp in ranked) / weight, 3)
    return {
        "total_matching_queries": len(ranked),
        "total_impressions": weight,
        "avg_position": round(sum(pos * imp for pos, imp in ranked) / weight, 1),
        "visibility_gap_score": gap,
        "opportunity_level": level(gap, config("scoring")["visibility_levels"]),
        "borrowed": not own,
    }
