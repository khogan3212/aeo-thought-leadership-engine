"""How much of a theme is people asking, or saying they are stuck."""
from execution.utils.settings import config
from execution.utils.textmatch import is_question, matches


def level(value, cfg):
    return "high" if value > cfg["high"] else "moderate" if value > cfg["moderate"] else "low"


def original_text(signal):
    """What the person wrote, not our summary of it."""
    return (signal.get("metadata") or {}).get("source_quote") or signal.get("content") or ""


def run(cluster: dict) -> dict:
    cfg = config("scoring")["answer_gap"]
    texts = [original_text(s) for s in cluster["signals"]]
    questions = sum(1 for t in texts if is_question(t))
    confused = sum(1 for t in texts if matches(t, cfg["confusion_terms"]))
    total = len(texts) or 1
    score = round(questions / total * cfg["question_share"] + confused / total * cfg["confusion_share"], 3)
    return {
        "question_density": round(questions / total, 3),
        "confusion_density": round(confused / total, 3),
        "answer_gap_score": score,
        "gap_level": level(score, cfg),
        "total_questions": questions,
    }
