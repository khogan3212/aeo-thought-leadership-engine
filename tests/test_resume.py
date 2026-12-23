"""A failed draft must not waste the finished ones, and must not publish half a plan."""
import json
import shutil

import author_plan
import pytest
import render
from conftest import ROOT
from test_full_run import run_all


@pytest.fixture
def plan(tmp_path, monkeypatch):
    """A staged run with nothing published, and a paid writer that can be told to fail."""
    run_all(tmp_path)
    shutil.rmtree(tmp_path / "dist")
    paths = author_plan.paths
    base = paths.OUT_DIR
    for name in [n for n in vars(paths) if n.endswith(("_PATH", "_DIR"))]:
        old = getattr(paths, name)
        if old.is_relative_to(base) and not old.is_relative_to(ROOT):
            monkeypatch.setattr(paths, name, tmp_path / old.relative_to(base))
    monkeypatch.setattr(paths, "PUBLISHED", (paths.CONTENT_PATH, paths.INTEL_PATH, paths.VOICES_PATH, paths.PAGE_PATH))
    paths.CONTENT_PATH.unlink()
    state = {"fail": None, "paid": []}

    def write(ctx, errors):
        state["paid"].append(ctx["id"])
        if len(set(state["paid"])) == state["fail"]:
            raise RuntimeError("down")
        return author_plan.write_offline(ctx)
    monkeypatch.setattr(author_plan, "writer", lambda: ("claude", write))
    return state


def test_a_rerun_writes_only_what_is_missing(plan, monkeypatch):
    paths = author_plan.paths
    plan["fail"] = 3
    with pytest.raises(SystemExit, match="still breaks the rules"):
        author_plan.main()
    assert not paths.CONTENT_PATH.exists()  # no partial plan
    finished = {i.rsplit("-", 1)[0] for i in plan["paid"][:2]}

    plan.update(fail=None, paid=[])
    monkeypatch.setenv("AEO_AS_OF", "2025-06-09")  # rerun a week later
    author_plan.main()
    topics = json.loads(paths.CONTENT_PATH.read_text())["topics"]
    assert not finished & {i.rsplit("-", 1)[0] for i in plan["paid"]} and len(plan["paid"]) == len(topics) - 2
    assert finished < {t["id"].rsplit("-", 1)[0] for t in topics}


def test_a_saved_draft_is_not_used_when_its_brief_changed(plan, monkeypatch):
    author_plan.main()
    plan["paid"].clear()
    monkeypatch.setenv("AUTHOR_MODEL", "another-model")
    author_plan.main()
    assert len(plan["paid"]) == len(set(plan["paid"])) > 2


def test_a_draft_that_fails_the_final_audit_is_written_again(plan, monkeypatch):
    author_plan.main()
    bad, count = plan["paid"][1], len(plan["paid"])
    monkeypatch.setattr(render.validate_content, "problems", lambda path: [])
    monkeypatch.setattr(render.audit_plan, "problems", lambda: [f"{bad}: wording matches a customer call"])
    with pytest.raises(SystemExit, match="nothing was published"):
        render.main()
    assert not (author_plan.paths.DIST_DIR / "content.json").exists()
    assert len(author_plan.load_drafts()) == count - 1
    plan["paid"].clear()
    author_plan.main()
    assert plan["paid"] == [bad]


def test_saved_drafts_go_once_the_plan_is_published(plan, monkeypatch):
    import match_article_prompts
    import match_article_signals
    author_plan.main()
    match_article_prompts.main(), match_article_signals.main()
    render.main()
    assert not author_plan.paths.DRAFTS_PATH.exists()
