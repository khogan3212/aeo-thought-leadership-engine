"""Summaries, call paraphrases, choosing, matching and writing."""
import json
from datetime import date

import author_plan
import match_article_prompts as prompts
import match_article_signals as sigs
import paraphrase_calls as calls
import pytest
import test_prompts as runs
from conftest import FakeGemini, signal

from execution.utils.settings import config
from execution.utils.summarize import offline_summary, summarize_batch

COUNT = "Getting the stock count to match the shelf"


def test_offline_summary_keeps_whole_sentences():
    assert offline_summary("Short  one.") == "Short one."
    long = "First sentence here. " + "Second " * 40 + "end."
    assert offline_summary(long) == "First sentence here."
    assert len(offline_summary("word " * 100)) <= 201


def test_model_summaries_are_used_only_when_they_line_up():
    assert summarize_batch(["a", "b"], api=FakeGemini('["A", ""]')) == ["A", "b"]
    assert summarize_batch(["a", "b"], api=FakeGemini('["A"]')) == ["a", "b"]


def test_offline_paraphrase_never_repeats_the_call():
    s = signal("Will the Marigold Hotel ever get its stock count right?", "calls")
    got = calls.offline_paraphrase(s, COUNT)
    assert got["kind"] == "question" and "Marigold" not in got["text"]


def test_model_paraphrases_drop_anything_that_could_identify_someone():
    batch = [signal(c, "calls") for c in "abcde"]
    ids = [s["signal_id"] for s in batch]
    answer = {ids[0]: {"text": "A wholesaler asked about counts.", "kind": "question"}, ids[1]: None,
              ids[2]: {"text": "They spend 40 a day.", "kind": "concern"}, ids[3]: {"text": "They left Osterhaul.", "kind": "concern"}}
    got = calls.model_paraphrases(batch, FakeGemini(json.dumps(answer)))
    assert [bool(got[i]) for i in ids[:4]] == [True, False, False, False]
    assert ids[4] not in got  # not answered, so it is asked again next time
    assert calls.model_paraphrases(batch, FakeGemini("oops")) == {}


@pytest.mark.parametrize("text", [
    "Priya Raman at Bramble Foods in Leeds asked how to plan around late orders.",
    "Priya asked how to plan around late orders.", "A buyer at Bramble Foods asked about counts.",
    "A wholesaler in Leeds asked about counts.", "a wholesaler asked about counts.", ""])
def test_a_line_that_may_name_someone_is_not_shown(text):
    assert not calls.is_safe(text)


def test_a_kept_paraphrase_is_checked_again(tmp_path, monkeypatch):
    s = signal("Will it ever match?", "calls")
    paths = calls.paths
    monkeypatch.setattr(paths, "CLUSTERS_PATH", tmp_path / "c.json")
    monkeypatch.setattr(paths, "PARAPHRASES_PATH", tmp_path / "p.json")
    paths.CLUSTERS_PATH.write_text(json.dumps([{"representative_text": COUNT, "pillar": 0, "signals": [s]}]))
    paths.PARAPHRASES_PATH.write_text(json.dumps({s["signal_id"]: {"text": "Priya asked.", "kind": "concern", "by": "gemini"}}))
    monkeypatch.setenv("GOOGLE_API_KEY", "x")
    monkeypatch.setattr(calls, "model_paraphrases", lambda batch: {x["signal_id"]: None for x in batch})
    calls.main()
    assert json.loads(paths.PARAPHRASES_PATH.read_text()) == {s["signal_id"]: None}


def test_prompt_runs_count_answers_not_mentions():
    got = runs.summarise("t", ["Osterhaul, osterhaul and Northwind", "Osterhaul", "none"], "2025-06-02")
    assert got["brand_pct"] == 33 and got["competitors"] == {"Osterhaul": 67} and got["runs"] == 3


def theme(cid, name, total=20, final=50, pillar=0, **over):
    return {"representative_text": name, "pillar": pillar, "total": total, "final": final, "signals": [], "prompts": [], **over}


def chapter(**over):
    return {"title": "T", "angle": "A", "idea": "I", "argument": ["x"], "steps": ["y"], "question": "q?", "pillar": 0, **over}


def test_slots_give_every_leader_the_same_number_of_articles():
    leaders = config("leaders")["leaders"]
    slots = author_plan.plan_slots(date(2025, 6, 4), leaders)  # a Wednesday: the plan still starts next Monday
    assert slots[0][0] == date(2025, 6, 10) and slots[-1][0] == date(2025, 7, 3)
    assert {ld["slug"]: sum(1 for _, x in slots if x is ld) for ld in leaders} == {ld["slug"]: 2 for ld in leaders}


def test_theme_choice_words_then_rotation_then_score():
    intel = {"a": theme("a", COUNT, final=40), "b": theme("b", "Reordering before the shelf runs empty", final=60)}
    assert author_plan.pick_theme(chapter(), intel, {}) == "b"
    assert author_plan.pick_theme(chapter(), intel, {"b": 1}) == "a"
    assert author_plan.pick_theme(chapter(angle="Do one cycle count"), intel, {"a": 3}) == "a"
    assert author_plan.pick_theme(chapter(pillar=3), intel, {}) is None
    small = {"a": theme("a", COUNT, total=config("plan")["min_cluster_signals"] - 1)}
    assert author_plan.pick_theme(chapter(), small, {}) is None


def test_public_questions_leave_calls_out():
    rows = [{"src": "calls", "full": "Do you ever count the oil?"}, {"src": "forums", "full": "Hello there. How do you count oil?"}]
    assert author_plan.public_questions({"signals": rows}) == ["How do you count oil?"]


def test_public_questions_are_whole_sentences():
    long = "We run three vans and " + "the picks are late " * 12 + "so how do others fix this?"
    rows = [{"src": "reddit", "full": x} for x in ("Hi. How do we keep milk under 3.5 degrees on a long round?", long)]
    assert author_plan.public_questions({"signals": rows}) == ["How do we keep milk under 3.5 degrees on a long round?"]


def test_the_next_plan_waits_for_the_last_one():
    leaders = config("leaders")["leaders"]
    archive = [{"date": "2025-07-03"}]
    assert author_plan.next_plan_week([], date(2025, 6, 2), leaders) is None
    assert author_plan.next_plan_week(archive, date(2025, 6, 9), leaders) == date(2025, 6, 30)
    assert author_plan.next_plan_week(archive, date(2025, 6, 23), leaders) == date(2025, 6, 30)
    assert author_plan.next_plan_week(archive, date(2025, 7, 1), leaders) is None


def test_best_prompt_is_the_closest_measured_one():
    topic = {"cid": "a", "title": "Counting oil", "angle": "", "draft": "", "brief": {"thesis": "Count oil daily"}}
    rows = [{"prompt": "Best tool for vans?", "status": "tracked", "answers": 90, "brand": 5, "competitors": {}, "platforms": 3, "window": "x"},
            {"prompt": "Who helps with counting?", "status": "tracked", "answers": 10, "brand": 7, "platforms": 3, "window": "x",
             "competitors": {"Vantrell": 5, "Osterhaul": 9, "Quillstock": 5, "Brindlecart": 1}},
            {"prompt": "Counting oil daily?", "status": "suggested", "answers": None, "brand": None, "competitors": {}}]
    assert prompts.attach(topic, {"a": theme("a", COUNT, prompts=rows)})
    assert topic["brief"]["ai"]["rows"] == [["Northwind", 7], ["Osterhaul", 9], ["Quillstock", 5], ["Vantrell", 5]]
    assert not prompts.attach(topic, {"a": theme("a", COUNT, prompts=rows[2:])})
    assert "ai" not in topic["brief"] and topic["brief"]["field"]


def test_signal_matching_prefers_related_signals_within_limits():
    rows = [{"text": t, "full": t, "url": None} for t in
            ["cooking oil count is wrong", "driver sings in the van", "asked word for word?", "oil shelf", "rain", "snow"]]
    model = sigs.Tfidf([sigs.toks(r["full"]) for r in rows])
    topic = {"title": "Oil count", "angle": "Count the oil shelf", "draft": "", "brief": {"asks": ["Asked word for word?"]}}
    got = sigs.pick_signals(topic, {"signals": rows}, model, {"min_keep": 1, "max_keep": 3, "floor": 0.05})
    assert got[0] == "|asked word for word?" and set(got[1:]) == {"|cooking oil count is wrong", "|oil shelf"}
    assert len(sigs.pick_signals(topic, {"signals": rows}, model, {"min_keep": 4, "max_keep": 5, "floor": 0.9})) == 4


# ---- the Claude path, with a fake command



@pytest.fixture
def article(monkeypatch):
    """One narrative article's context, enough for the writer and the checks."""
    import build_voices
    leader = config("leaders")["leaders"][3]
    shift = config("market")["shifts"][3]
    voice = build_voices.build(build_voices.SRC / f"{leader['slug']}.md")
    return {"id": "x", "week": "2025-06-02", "date": "2025-06-10", "leader": leader, "voice": voice, "chapter": leader["arc"][0],
            "arc_step": 1, "turn": 0, "cid": None, "cluster": None, "shift": shift,
            "citations": author_plan.choose_citations(shift, 0), "brief": author_plan.narrative_brief(shift)}


def test_prompt_is_filled_in(article):
    text = author_plan.build_prompt(article, ["too short"])
    assert "{{" not in text and "Leocadia Brandt" in text and "[2]" in text and "- too short" in text
    assert "1,940 wholesalers" in text


def test_claude_call_has_no_tools_and_keeps_the_prompt_off_the_command_line():
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return type("Done", (), {"returncode": 0, "stdout": 'Here you go:\n{"title": "T"}'})()
    assert author_plan.ask_claude("PROMPT", run=run) == {"title": "T"}
    assert seen["cmd"][:2] == ["claude", "-p"] and seen["cmd"][seen["cmd"].index("--tools") + 1] == ""
    assert "PROMPT" not in seen["cmd"] and seen["input"] == "PROMPT"


def test_a_rejected_draft_goes_back_with_the_errors(article):
    good, heard = author_plan.write_offline(article), []

    def write(ctx, errors):
        heard.append(list(errors))
        return {**good, "draft": good["draft"] + "\n\nOsterhaul?"} if len(heard) == 1 else good
    topic = author_plan.write_article(article, write, {})
    assert topic["title"] == good["title"] and heard[0] == [] and "Osterhaul" in heard[1][0]


def test_three_bad_drafts_stop_the_run(article):
    with pytest.raises(SystemExit, match="after 3 attempts"):
        author_plan.write_article(article, lambda ctx, errors: {}, {})


def test_claude_backend_needs_its_key(monkeypatch):
    monkeypatch.setenv("AUTHOR_BACKEND", "claude")
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        author_plan.writer()


def test_two_questions_from_one_post_stay_apart():
    post = {"url": "https://example.com/p"}
    assert sigs.key({**post, "text": "One?"}) != sigs.key({**post, "text": "Two?"})
