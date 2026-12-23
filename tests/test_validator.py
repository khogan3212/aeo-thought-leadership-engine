"""Every rule in the gate: the sample plan passes, and one change at a time makes it fail."""
import copy
import json

import audit_plan as audit
import pytest
import validate_content as v
from test_full_run import run_all

from execution.utils import paths


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = run_all(tmp_path_factory.mktemp("built"))
    read = lambda name: json.loads((out / "dist" / name).read_text())  # noqa: E731
    clusters = json.loads((out / ".tmp" / "opportunity_clusters.json").read_text())
    calls = [s["content"] for c in clusters for s in c["signals"] if s["source_name"] == "calls"]
    return read("content.json"), read("intel.json"), calls


@pytest.fixture
def content(built):
    return copy.deepcopy(built[0])


def test_the_sample_plan_passes(built):
    assert v.check_content(built[0], built[1]) == []


def put(path, value):
    """A change that sets topics[0]<path> to value."""
    def change(c):
        node = c["topics"][0]
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    return change


def draft(change):
    def apply(c):
        c["topics"][0]["draft"] = change(c["topics"][0]["draft"])
    return apply


def add(text):
    return draft(lambda d: d.replace("\n\n", f"\n\n{text}\n\n", 1))


def whole(fn):
    return fn


CASES = {
    "missing field": (put(["hook"], ""), "missing 'hook'"),
    "missing promo": (put(["promo"], {}), "missing 'promo'"),
    "unknown leader": (put(["exec"], "someone-else"), "unknown leader"),
    "bad source": (put(["source"], "gut feeling"), "source must be"),
    "unknown theme": (put(["cid"], "nope"), "not in intel.json"),
    "narrative with a theme": (put(["source"], "narrative"), "has no theme"),
    "bad pillar": (put(["pillar"], 9), "pillar must be"),
    "bad chapter": (put(["arc_step"], 0), "arc_step must be"),
    "bad date": (put(["date"], "Tuesday"), "date must be"),
    "wrong format": (put(["formats"], ["Podcast"]), "formats must be"),
    "thin playbook": (put(["playbook", "data"], ["one"]), "playbook needs"),
    "no thesis": (put(["brief", "thesis"], ""), "brief.thesis missing"),
    "too few stats": (put(["brief", "stats"], [{"v": "1", "l": "x"}]), "brief.stats needs"),
    "no prompt and no reason": (put(["brief", "field"], ""), "brief.field must say why"),
    "prompt without a count": (put(["brief", "ai"], {"q": "?", "n": None, "when": "x", "rows": [["Northwind", 1]]}), "integer n"),
    "prompt without us": (put(["brief", "ai"], {"q": "?", "n": 3, "when": "x", "rows": [["Vantrell", 1]]}), "must include Northwind"),
    "share above 100": (put(["brief", "ai"], {"q": "?", "n": 3, "when": "x", "rows": [["Northwind", 101]]}), "integers 0-100"),
    "too short": (draft(lambda d: d[:700] + " [2]?"), "words (want"),
    "too long": (add("word " * 800), "words (want"),
    "no closing question": (draft(lambda d: d.replace("?", ".")), "end with a question"),
    "one source": (whole(lambda c: c["topics"][0]["citations"].pop()), "at least 2 cited"),
    "marker with no source": (add("Really [7]."), "marker out of range [7]"),
    "source never used": (draft(lambda d: d.replace("[2]", "")), "never cited in the draft: [2]"),
    "plain http source": (put(["citations", 0, "url"], "http://example.com"), "https url"),
    "competitor": (add("Unlike Quill Stock, we wait."), "names a competitor ('Quillstock')"),
    "internal term": (add("Our demand score is high."), "internal term ('demand score')"),
    "answer share": (add("We appear in 9% of answers."), "AI-answer share"),
    "long dash": (add("Count now — not later."), "em or en dash"),
    "figure from nowhere": (add("It saves 83% of the time."), "figure 83 is not"),
    "figure from nowhere in the title": (put(["title"], "97% of wholesalers lose stock"), "title: figure 97 is not"),
    "figure from nowhere in the angle": (put(["angle"], "It costs 5000 cases a year"), "angle: figure 5000 is not"),
    "figure from nowhere in the hook": (put(["hook"], "Save 97% of stock"), "hook: figure 97 is not"),
    "figure from nowhere in the thesis": (put(["brief", "thesis"], "Save 97% of stock"), "thesis: figure 97 is not"),
    "competitor in the title": (put(["title"], "Better than Vantrell"), "title names a competitor"),
    "competitor in the hook": (put(["hook"], "Vantrell customers wait"), "hook names a competitor"),
    "internal term in the hook": (put(["hook"], "Our demand score is high"), "hook exposes an internal term"),
    "single digit growth": (add("We grew 9x."), "figure 9 is not"),
    "single digit ratio": (add("We won 3 in 5 deals."), "figure 3 is not"),
    "company figure with another unit": (add("We planned 6.2 billion deliveries."), "figure 6.2 is not"),
    "company figure misused": (add("We hired 1,940 people."), "not next to 'wholesalers'"),
    "too many charts": (whole(lambda c: c["topics"][0].update(charts=c["topics"][0]["charts"] * 3)), "at most 2 charts"),
    "chart type": (put(["charts", 0, "type"], "pie"), "type must be"),
    "chart unit": (put(["charts", 0, "unit"], "kg"), "unit must be"),
    "chart title": (put(["charts", 0, "title"], ""), "missing title"),
    "chart citation": (put(["charts", 0, "cite"], 5), "cite must point"),
    "chart with one row": (put(["charts", 0, "rows"], [["a", 19]]), "needs 2-5 rows"),
    "chart bad row": (put(["charts", 0, "rows"], [["a", 19], ["b", "x"]]), "bad row"),
    "chart value is part of another number": (put(["charts", 0, "rows"], [["a", 19], ["b", 4]]), "value 4 is not in"),
    "chart highlight": (put(["charts", 0, "hl"], 8), "hl must be"),
    "chart names a competitor": (put(["charts", 0, "subtitle"], "Vantrell customers"), "chart 1 names a competitor"),
    "quote not in the draft": (put(["promo", "quote"], "I never said this."), "word for word"),
    "promo without the link": (put(["promo", "post"], "Hello?"), "Read the full article"),
    "promo names a competitor": (put(["promo", "post"], "Osterhaul. Read the full article: [link]"), "promo names a competitor"),
    "promo figure": (put(["promo", "post"], "Save 4 hours. Read the full article: [link]"), "promo figure 4"),
    "week is not a Monday": (whole(lambda c: c["meta"].update(week="2025-06-03")), "not a Monday"),
    "no week": (whole(lambda c: c["meta"].update(week="soon")), "ISO date"),
    "too few articles": (whole(lambda c: c.update(topics=c["topics"][:2])), "expected 4-12 articles"),
    "same id twice": (whole(lambda c: c["archive"].append(c["topics"][0])), "duplicate article ids"),
    "broken archive entry": (whole(lambda c: c["archive"].append({**c["topics"][0], "id": "old", "title": ""})), "old: missing 'title'"),
    "pillar without research": (whole(lambda c: c["market"]["shifts"].pop()), "no research for the pillar"),
    "research without a title": (whole(lambda c: c["market"]["shifts"][0].update(title=" ")), "needs title and summary"),
    "research without a source": (whole(lambda c: c["market"]["shifts"][0].update(cites=[])), "at least one citation"),
    "research without a fact": (whole(lambda c: c["market"]["shifts"][0]["cites"][0].update(fact="")), "label, https url and fact"),
    "research by a competitor": (whole(lambda c: c["market"]["shifts"][0]["cites"][0].update(label="Vantrell report")), "market shift 1 names a competitor"),
}


@pytest.mark.parametrize("name", CASES)
def test_each_rule_catches_its_problem(name, content, built):
    change, message = CASES[name]
    change(content)
    assert any(message in e for e in v.check_content(content, built[1])), v.check_content(content, built[1])


def test_digits_that_are_not_claims_pass(content, built):
    add("In Q3 the B2B orders close at 6am, or 10:30 pm on Fridays.\n\n1. Count.\n2. Write it down.")(content)
    assert v.check_content(content, built[1]) == []


def test_archived_articles_are_not_held_to_the_current_length(content, built):
    content["archive"].append({**content["topics"][0], "id": "old", "draft": "Short."})
    assert v.check_content(content, built[1]) == []


def test_missing_files_fail_the_gate(tmp_path, capsys):
    assert v.main(tmp_path / "none.json") == 1
    assert "cannot read" in capsys.readouterr().out


# ---- the audit

FOUNDATION = (paths.CONTEXT_DIR / "business_overview.md").read_text()

AUDIT_CASES = {
    "theme": lambda c: c["topics"][0].update(pillar=3),
    "arcs": lambda c: c["topics"][0].update(arc_step=2, fit=c["topics"][0]["fit"].replace("Chapter 1", "Chapter 2")),
    "stats": lambda c: c["topics"][0]["brief"]["stats"][0].update(v="999"),
    "evidence": lambda c: c["topics"][0]["brief"]["asks"].append("Did anybody ask this?"),
    "content": lambda c: c["topics"][0].update(title=c["topics"][1]["title"]),
    "market": lambda c: c["market"]["shifts"][0]["stat"].update(v="77%"),
}


def test_audit_passes_the_sample(built):
    assert audit.audit(*built, FOUNDATION) == {}


@pytest.mark.parametrize("area", AUDIT_CASES)
def test_audit_catches(area, content, built):
    AUDIT_CASES[area](content)
    assert area in audit.audit(content, built[1], built[2], FOUNDATION)


def test_audit_catches_call_wording_and_untraceable_figures(content, built):
    content["topics"][0]["draft"] += " " + built[2][0]
    assert "customer call" in audit.audit(content, built[1], built[2], FOUNDATION)["guardrails"][0]
    assert len(audit.audit(built[0], built[1], [], "")["guardrails"]) == 2


@pytest.mark.parametrize("path", [["title"], ["angle"], ["hook"], ["brief", "thesis"], ["promo", "quote"], ["playbook", "data"]])
def test_audit_catches_call_wording_in_every_field(path, content, built):
    put(path, [built[2][0]] if path[-1] == "data" else built[2][0])(content)
    assert "customer call" in audit.audit(content, built[1], built[2], FOUNDATION)["guardrails"][0]


def test_curly_quotes_do_not_hide_call_wording(content, built):
    call = "We don't know what's on the shelf until it's gone"  # every run of seven words has an apostrophe
    put(["title"], "He said \u2018" + call.replace("'", "\u2019") + "\u2019")(content)
    assert "customer call" in audit.audit(content, built[1], [call], FOUNDATION)["guardrails"][0]


def test_audit_catches_call_wording_on_a_theme_page(built):
    intel = copy.deepcopy(built[1])
    row = next(s for c in intel.values() for s in c["signals"] if s["src"] == "calls")
    row["full"] = built[2][0]
    assert "guardrails" in audit.audit(built[0], intel, built[2], FOUNDATION)
