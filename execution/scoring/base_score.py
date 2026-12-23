"""
Base opportunity scoring.

Reads .tmp/opportunity_clusters.json, writes .tmp/opportunity_scored.json. Weights and terms are in
config/scoring.json. Everything is deterministic except business relevance, which Gemini rates when
GOOGLE_API_KEY is set; without a key a word-overlap stand-in rates it.
"""
import json
import re
from datetime import date, timedelta

from execution.utils import gemini, paths
from execution.utils.settings import as_of, config
from execution.utils.textmatch import matches

RELEVANCE_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")


def normalize(value, max_value):
    return min(value / max_value, 1) if max_value else 0


def strategic_hint_score(text):
    return 1.0 if matches(text, config("scoring")["strategic_terms"]) else 0.0


def icp_fit_score(text):
    icp = config("scoring")["icp_fit"]
    if matches(text, icp["poor_terms"]):
        return icp["poor"]
    return icp["good"] if matches(text, icp["good_terms"]) else icp["other"]


def momentum_score(signals):
    """Share of the cluster's signals from the last few days (a shorter window than the export)."""
    cutoff = as_of() - timedelta(days=config("scoring")["momentum_days"])
    recent = sum(1 for s in signals if date.fromisoformat(s["date"][:10]) >= cutoff)
    return round(recent / len(signals), 4) if signals else 0


def load_business_context():
    return "\n\n".join(p.read_text(encoding="utf-8") for p in sorted(paths.CONTEXT_DIR.glob("*.md")))


def offline_relevance(cluster, context):
    """Stand-in for the model: how much of the cluster's name appears in the business context."""
    words = {w[:5] for w in re.findall(r"[a-z]{4,}", cluster["representative_text"].lower())}
    known = {w[:5] for w in re.findall(r"[a-z]{4,}", context.lower())}
    return round(0.4 + 0.6 * len(words & known) / len(words), 3) if words else config("scoring")["relevance_default"]


def score_business_relevance(clusters, api=None):
    """{cluster_id: 0..1}. A cluster the model leaves out gets the default."""
    context, default = load_business_context(), config("scoring")["relevance_default"]
    if not (api or gemini.available()):
        return {c["cluster_id"]: offline_relevance(c, context) for c in clusters}
    listing = "\n".join(f"{i}. [{c['cluster_id']}] {c['representative_text']}" for i, c in enumerate(clusters, 1))
    prompt = f"""You are scoring content opportunity clusters for relevance to a business.

## Business context
{context[:4000]}

## Clusters to score
{listing}

Rate each cluster from 0.0 (no connection to this business) to 1.0 (directly about what it sells).
Respond ONLY with a JSON object mapping cluster_id to score, for example {{"abc123": 0.8}}"""
    got = gemini.generate_json(prompt, models=RELEVANCE_MODELS, api=api)
    got = got if isinstance(got, dict) else {}
    out = {}
    for c in clusters:
        try:
            out[c["cluster_id"]] = min(max(float(got.get(c["cluster_id"], default)), 0.0), 1.0)
        except (TypeError, ValueError):
            out[c["cluster_id"]] = default
    return out


def llm_gaps():
    """{theme: room to grow in AI answers} from the tracked prompts that belong to each theme."""
    try:
        snapshot = json.loads(paths.SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    shares = {}
    for p in snapshot:
        if not p["branded"]:
            shares.setdefault(p["theme"], []).append(p["brand_pct"])
    return {theme: round(1 - sum(v) / len(v) / 100, 4) for theme, v in shares.items()}


def score_clusters(clusters, gaps=None, api=None):
    """Score every cluster that supports a pillar. The unmapped bucket is noise, so it is not scored."""
    cfg = config("scoring")
    clusters = [c for c in clusters if c.get("pillar") is not None]
    if not clusters:
        return []
    gaps = gaps if gaps is not None else llm_gaps()
    relevance = score_business_relevance(clusters, api=api)
    top_signals = max(c["total_signals"] for c in clusters)
    top_weight = max(c["engagement_totals"].get("weight_total", 0) for c in clusters)

    scored = []
    for c in clusters:
        name = c["representative_text"]
        parts = {
            "demand": normalize(c["total_signals"], top_signals),
            "llm_gap": gaps.get(name, cfg["llm_gap_unknown"]),
            "strategic_hint": strategic_hint_score(name),
            "diversity": normalize(len(c["source_distribution"]), cfg["sources_for_full_diversity"]),
            "icp_fit": icp_fit_score(name),
            "engagement": max(normalize(c["engagement_totals"].get("weight_total", 0), top_weight), 0),
            "relevance": relevance[c["cluster_id"]],
        }
        base = round(sum(parts[k] * w for k, w in cfg["base_weights"].items()), 4)
        momentum = momentum_score(c["signals"])
        if parts["relevance"] < cfg["relevance_threshold"]:
            print(f"  dropped '{name}': relevance {parts['relevance']} is below the threshold")
            continue
        scored.append({**c, "base_score": base,
                       "score_breakdown": {**{k: round(v, 4) for k, v in parts.items()}, "momentum": momentum}})
    scored.sort(key=lambda c: (-c["base_score"], c["cluster_id"]))
    return scored


def run():
    clusters = json.loads(paths.CLUSTERS_PATH.read_text(encoding="utf-8"))
    scored = score_clusters(clusters)
    paths.SCORED_PATH.write_text(json.dumps(scored, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  scored {len(scored)} clusters")


if __name__ == "__main__":
    run()
