import pytest
from cluster_claude import build_cluster
from conftest import FakeGemini, signal

from execution.analysis import topic_answer_gap, topic_competitive_landscape, topic_intent_analysis, topic_performance_gap
from execution.scoring import base_score, final_score
from execution.utils import gemini
from execution.utils.settings import config

COUNT, ROUTES = "Getting the stock count to match the shelf", "Planning delivery routes around real drop times"


def two_clusters():
    big = build_cluster(COUNT, [signal(f"stock count question {i}?", s) for i, s in enumerate(["forums", "reddit", "gsc", "forums"])])
    small = build_cluster(ROUTES, [signal("routes", day="2025-05-01")])
    return [small, big, build_cluster("Outside the current story", [signal(f"noise {i}") for i in range(50)])]


def test_weights_add_up():
    cfg = config("scoring")
    assert sum(cfg["base_weights"].values()) == pytest.approx(1) and sum(cfg["final_weights"].values()) == pytest.approx(1)


def test_base_score_ranks_and_ignores_the_unmapped_bucket():
    scored = base_score.score_clusters(two_clusters(), gaps={COUNT: 0.9})
    assert [c["representative_text"] for c in scored] == [COUNT, ROUTES]
    top, low = (c["score_breakdown"] for c in scored)
    assert top["demand"] == 1 and low["demand"] == 0.25  # not measured against the 50 noise signals
    assert (top["llm_gap"], low["llm_gap"]) == (0.9, config("scoring")["llm_gap_unknown"])
    assert (top["momentum"], low["momentum"]) == (1, 0)
    expected = sum(top[k] * w for k, w in config("scoring")["base_weights"].items())
    assert scored[0]["base_score"] == pytest.approx(expected, abs=1e-3)


def test_relevance_from_the_model_is_checked_and_can_drop_a_theme():
    small, big, _ = two_clusters()
    api = FakeGemini('```json\n{"%s": 0.05, "%s": "high"}\n```' % (small["cluster_id"], big["cluster_id"]))
    scored = base_score.score_clusters([small, big], gaps={}, api=api)
    assert [c["representative_text"] for c in scored] == [COUNT]
    assert scored[0]["score_breakdown"]["relevance"] == config("scoring")["relevance_default"]


def test_buyer_fit_and_hint_terms():
    icp = config("scoring")["icp_fit"]
    assert [base_score.icp_fit_score(t) for t in ("hobby stock", "stock", "weather")] == [icp["poor"], icp["good"], icp["other"]]
    assert base_score.strategic_hint_score("cold chain") == 1 and base_score.strategic_hint_score("rota") == 0


def test_answer_gap_reads_the_original_text():
    got = topic_answer_gap.run({"signals": [signal("Summary", source_quote="How do I count?"), signal("I am not sure"), signal("Fine")]})
    assert got["total_questions"] == 1
    assert got["answer_gap_score"] == pytest.approx((0.65 + 0.35) / 3, abs=1e-3) and got["gap_level"] == "moderate"


def test_competitive_density_never_passes_one():
    got = topic_competitive_landscape.run({"signals": [signal("Osterhaul vs Brindlecart vs Vantrell"), signal("nobody")]})
    assert got["competitive_density"] == 0.5 and got["total_competitor_mentions"] == 3


@pytest.mark.parametrize("text, stage", [
    ("Quillstock vs paper", "decision"), ("how to count", "consideration"), ("show me the shelf", "awareness"), ("canvas bags", "awareness")])
def test_intent_uses_whole_words(text, stage):
    assert topic_intent_analysis.classify_intent(text) == stage


def test_position_curve_is_joined_up():
    gap = topic_performance_gap.position_gap
    assert [gap(1), gap(4), gap(60), gap(500)] == [0, 0.15, 1, 1]
    values = [gap(p / 2) for p in range(2, 140)]
    assert values == sorted(values)


def test_performance_gap_weights_by_impressions_and_skips_missing_positions():
    own = [signal("a", "gsc", avg_position=1, impressions=300), signal("b", "gsc", avg_position=60, impressions=100),
           signal("c", "gsc", avg_position=None, impressions=900)]
    got = topic_performance_gap.run({"representative_text": COUNT, "signals": own}, [])
    assert got["visibility_gap_score"] == 0.25 and got["total_matching_queries"] == 2 and not got["borrowed"]


def test_performance_gap_borrows_related_queries():
    pool = [signal("count on me lyrics", "gsc", avg_position=9, impressions=5), signal("wholesale delivery", "gsc", avg_position=9, impressions=5)]
    got = topic_performance_gap.run({"representative_text": COUNT, "signals": [signal("x")]}, pool)
    assert got["borrowed"] and got["total_matching_queries"] == 1  # "delivery" alone is too general to match
    assert topic_performance_gap.run({"representative_text": COUNT, "signals": [signal("x")]}, [])["avg_position"] is None


def analysed(**over):
    base = {"representative_text": "x", "base_score": 0.5, "total_signals": 10, "internal_count": 0, "cluster_id": "c",
            "source_distribution": {"a": 1}, "signal_type_distribution": {"a": 1},
            "analysis": {"answer_gap": {"answer_gap_score": 0.4}, "performance_gap": {"visibility_gap_score": 0.5},
                         "intent": {"decision_ratio": 0.2}, "competitive_landscape": {"competitive_density": over.pop("density", 0)}}}
    return {**base, **over}


def test_final_score_penalties():
    cfg = config("scoring")
    plain, parts = final_score.compute_final_score(analysed())
    assert plain == pytest.approx(sum(parts.values()), abs=1e-3)
    assert final_score.compute_final_score(analysed(density=0.5))[0] == pytest.approx(plain - 0.5 * cfg["competition_penalty"], abs=1e-3)
    assert final_score.compute_final_score(analysed(internal_count=6))[0] == pytest.approx(plain - cfg["internal_penalty"], abs=1e-3)
    assert final_score.compute_final_score(analysed(internal_count=5))[0] == plain


def test_ranking_order_is_stable_on_ties():
    ranked = final_score.rank([analysed(cluster_id="b"), analysed(cluster_id="a"), analysed(cluster_id="z", base_score=0.9)])
    assert [c["cluster_id"] for c in ranked] == ["z", "a", "b"]


def test_gemini_retries_then_falls_back():
    waits = []
    api = FakeGemini(Exception("503 busy"), "yes")
    assert gemini.generate("q", api=api, sleep=waits.append) == "yes" and waits == [2]
    api = FakeGemini(Exception("400 bad"), Exception("400 bad"))
    assert gemini.generate("q", api=api) is None  # each model once, no retry on a bad request
    assert gemini.generate_json("q", api=FakeGemini("not json")) is None
