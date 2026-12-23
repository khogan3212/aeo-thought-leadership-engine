"""How crowded a theme is: the share of its signals that name a competitor."""
from collections import Counter

from execution.analysis.topic_answer_gap import level, original_text
from execution.utils.settings import config
from execution.utils.textmatch import names_any


def run(cluster: dict) -> dict:
    patterns = {c["name"]: c["pattern"] for c in config("competitors")["competitors"]}
    named = [names_any(original_text(s), patterns) for s in cluster["signals"]]
    # Signals, not mentions: one comparison post that lists four rivals is still one signal.
    density = sum(1 for n in named if n) / (len(named) or 1)
    landscape = Counter(name for names in named for name in names)
    return {
        "competitive_density": round(density, 3),
        "competition_level": level(density, config("scoring")["competition"]),
        "total_competitor_mentions": sum(landscape.values()),
        "landscape": dict(sorted(landscape.items())),
    }
