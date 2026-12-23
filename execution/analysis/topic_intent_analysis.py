"""Where in the buying process a theme's signals sit."""
from collections import Counter

from execution.utils.settings import config
from execution.utils.textmatch import matches


def classify_intent(text: str) -> str:
    cfg = config("scoring")["intent"]
    if matches(text, cfg["decision_terms"]):
        return "decision"
    return "consideration" if matches(text, cfg["consideration_terms"]) else "awareness"


def run(cluster: dict) -> dict:
    counts = Counter(classify_intent(s["content"]) for s in cluster["signals"])
    decision_ratio = counts["decision"] / (len(cluster["signals"]) or 1)
    if decision_ratio > config("scoring")["intent"]["decision_share"]:
        stage = "decision"
    else:
        stage = "consideration" if counts["consideration"] > counts["awareness"] else "awareness"
    return {
        "intent_distribution": {k: counts[k] for k in ("awareness", "consideration", "decision")},
        "dominant_buying_stage": stage,
        "decision_ratio": round(decision_ratio, 3),
    }
