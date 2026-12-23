#!/usr/bin/env python3
"""Rule-based clustering: group the eligible signals into themes with the curated rules in
cluster_themes.py (no embeddings), in the shape the scorers expect. The rules were drafted with
Claude and are reviewed by a person, hence the name; no model is called here.

Reads .tmp/signals_raw.jsonl, writes .tmp/opportunity_clusters.json."""
import hashlib
import json
import re
from collections import Counter

from cluster_themes import THEME_PILLAR, UNMAPPED, assign  # also puts the project on sys.path
from execution.clustering.cluster_signals import is_aeo_eligible
from execution.utils import paths
from execution.utils.settings import config
from execution.utils.textmatch import is_question, matches

INTERNAL_SOURCES = {"calls"}
ENGAGEMENT_KEYS = ("clicks", "impressions", "comments", "post_score")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_customer_signal(signal):
    """A call excerpt counts only when the customer asks or raises something. Logistics, small talk
    and our own team's training calls are not buyer signals."""
    cfg, text = config("sources")["calls"], signal["content"]
    if re.search(cfg["internal_title"], signal["metadata"].get("call_title") or "", re.I):
        return False
    return (is_question(text) or matches(text, cfg["ask_terms"])) and not matches(text, cfg["logistics_terms"])


def dedupe_key(signal):
    """Near-duplicate posts share an opening sentence, whatever the punctuation."""
    text = signal["content"]
    title = re.split(r"(?<=[.?!])\s", text, maxsplit=1)[0]
    return " ".join(re.findall(r"\w+", (title if len(title) >= 20 else text).lower()))[:90]


def place(signal, reviewed):
    """The theme for one signal, or None when a reviewer dropped it."""
    verdict = reviewed.get(signal["signal_id"])
    if verdict == "drop":
        return None
    if verdict:
        return verdict if verdict in THEME_PILLAR else UNMAPPED
    if signal["source_name"] == "calls" and not is_customer_signal(signal):
        return UNMAPPED
    theme = assign(signal["content"], signal["source_name"])
    title = signal["metadata"].get("title")
    if theme == UNMAPPED and title:  # "Where do you start looking?" only makes sense under its post title
        theme = assign(f"{title} {signal['content']}", signal["source_name"])
    return theme


def build_cluster(theme, signals):
    multiplier = config("scoring")["engagement_multiplier"]
    engagement = Counter()
    for s in signals:
        # Weights mean different things per source (impressions, votes), so each gets its own multiplier.
        engagement["weight_total"] += (s.get("weight") or 0) * multiplier.get(s["source_name"], 1.0)
        for k in ENGAGEMENT_KEYS:
            engagement[k] += s["metadata"].get(k) or 0
    internal = sum(1 for s in signals if s["source_name"] in INTERNAL_SOURCES)
    return {
        "cluster_id": sha(theme)[:12],
        "representative_text": theme,
        "pillar": THEME_PILLAR.get(theme),
        "total_signals": len(signals),
        "source_distribution": dict(sorted(Counter(s["source_name"] for s in signals).items())),
        "signal_type_distribution": dict(sorted(Counter(s["signal_type"] for s in signals).items())),
        "internal_count": internal,
        "external_count": len(signals) - internal,
        "engagement_totals": {k: round(v, 3) for k, v in sorted(engagement.items())},
        "signals": signals,
    }


def cluster(signals, reviewed=None):
    groups, seen = {}, set()
    for s in signals:
        if not is_aeo_eligible(s):
            continue
        key = dedupe_key(s)
        if key in seen:
            continue
        seen.add(key)
        theme = place(s, reviewed or {})
        if theme:
            groups.setdefault(theme, []).append(s)
    clusters = [build_cluster(theme, group) for theme, group in groups.items()]
    return sorted(clusters, key=lambda c: (-c["total_signals"], c["representative_text"]))


def main():
    signals = [json.loads(line) for line in paths.SIGNALS_RAW_PATH.read_text(encoding="utf-8").splitlines()]
    clusters = cluster(signals, config("reviewed_signals"))
    paths.CLUSTERS_PATH.write_text(json.dumps(clusters, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  {len(clusters)} clusters from {len(signals)} signals in the window")
    for c in clusters:
        print(f"  {c['total_signals']:3d}  {c['representative_text'][:58]:<58}  {','.join(c['source_distribution'])}")


if __name__ == "__main__":
    main()
