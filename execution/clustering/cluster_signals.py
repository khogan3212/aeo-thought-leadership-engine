"""
Embedding clusters: a second opinion on the keyword themes.

The weekly run groups signals with the curated rules in scripts/weekly/cluster_claude.py. This module
groups the same signals by meaning, to show what the rules miss. It is optional and nothing downstream
reads its output.

    python -m execution.clustering.cluster_signals      -> .tmp/embedding_clusters.json

With GOOGLE_API_KEY it uses Gemini embeddings. Without a key it uses hashed word counts, an offline
stand-in that only sees shared words. Similarity thresholds differ for the two.
"""
import hashlib
import json
import math
import re
from collections import Counter

from execution.utils import gemini, paths

EMBED_MODEL = "models/gemini-embedding-001"
SETTINGS = {"gemini": {"threshold": 0.72, "min_size": 5, "max_size": 40},
            "offline": {"threshold": 0.3, "min_size": 3, "max_size": 40}}

ELIGIBLE_TYPES = {"search_query", "external_question", "forum_question", "forum_discussion",
                  "podcast_episode", "industry_coverage", "sales_call_signal"}

STOP = set("a an the and or of to in on for with at by from is are be it this that you your we our i my do does did "
           "how what why when where which who can should has have not no so if as".split())


def is_aeo_eligible(signal):
    """Signals from the market. AI-visibility snapshots measure us, so they never form a theme."""
    return signal.get("signal_type") in ELIGIBLE_TYPES


def offline_embedding(text, size=512):
    """Stand-in for an embedding model: word counts hashed into a fixed-length vector."""
    vec = [0.0] * size
    for word, n in Counter(re.findall(r"[a-z]{3,}", (text or "").lower())).items():
        if word not in STOP:
            slot = int(hashlib.md5(word.rstrip("s").encode()).hexdigest(), 16) % size
            vec[slot] += 1 + math.log(n)
    return vec


def embed_texts(texts, api=None, batch=50):
    if not (api or gemini.available()):
        return [offline_embedding(t) for t in texts]
    api, out = api or gemini.client(), []
    for i in range(0, len(texts), batch):
        out += [e.values for e in api.models.embed_content(model=EMBED_MODEL, contents=texts[i:i + batch]).embeddings]
    return out


def cosine_sim(a, b):
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


def cluster_embeddings(embeddings, threshold, max_size):
    """
    Anchor-based clustering with a size cap. The first signal in each cluster stays its fixed
    anchor (no drifting centroid), which stops one large cluster absorbing everything.
    """
    labels, anchors, counts = [], [], []
    for vec in embeddings:
        best, best_sim = None, threshold
        for cid, anchor in enumerate(anchors):
            sim = cosine_sim(vec, anchor) if counts[cid] < max_size else -1
            if sim >= best_sim:
                best, best_sim = cid, sim
        if best is None:
            best = len(anchors)
            anchors.append(vec)
            counts.append(0)
        labels.append(best)
        counts[best] += 1
    return labels


def label_for(texts, api=None):
    """A topic label from the model, or the shortest member text offline."""
    if api or gemini.available():
        prompt = ("Write a concise 8-15 word topic label describing the core shared intent.\n"
                  "Be specific. Do not mention specific brands.\n\nSignals:\n" + "\n".join(texts[:7]))
        if answer := gemini.generate(prompt, api=api):
            return answer.strip()
    return min(texts, key=lambda t: (len(t), t))


def run():
    # Call wording is confidential, and this output is meant to be read, so calls stay out of it.
    signals = [json.loads(line) for line in paths.SIGNALS_RAW_PATH.read_text(encoding="utf-8").splitlines()]
    signals = sorted((s for s in signals if is_aeo_eligible(s) and s["source_name"] != "calls"),
                     key=lambda s: s["signal_id"])
    mode = "gemini" if gemini.available() else "offline"
    opts = SETTINGS[mode]
    labels = cluster_embeddings(embed_texts([s["content"] for s in signals]), opts["threshold"], opts["max_size"])
    groups = {}
    for label, s in zip(labels, signals):
        groups.setdefault(label, []).append(s)
    clusters = [{"label": label_for([s["content"] for s in g]), "size": len(g), "signals": [s["content"] for s in g]}
                for g in groups.values() if len(g) >= opts["min_size"]]
    clusters.sort(key=lambda c: (-c["size"], c["label"]))
    out = paths.TMP_DIR / "embedding_clusters.json"
    out.write_text(json.dumps(clusters, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ok] {out.name}: {len(clusters)} clusters from {len(signals)} signals ({mode})")
    return clusters


if __name__ == "__main__":
    run()
