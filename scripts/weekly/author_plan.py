#!/usr/bin/env python3
"""Choose the month's articles and write them.

Choosing is deterministic. Each calendar slot goes to a leader, takes the next unwritten chapter of that
leader's arc, and picks the theme in the chapter's pillar that fits it best. A chapter whose pillar has too
little demand becomes a "narrative" article with no theme behind it.

Writing has two backends (AUTHOR_BACKEND):
  offline  a template stand-in that joins the chapter notes, the voice profile and the cited facts
  claude   the Claude Code CLI, one call per article, using weekly_prompt.md. Needs ANTHROPIC_API_KEY.
           A draft that breaks a rule goes back with the errors, at most three times.

Every number on the brief comes from intel.json, never from the writer.

Drafts from Claude are saved as they pass, in .tmp/drafts.json. If a later one fails, nothing is staged, and the
next run picks up the saved ones.

Reads intel.json, voices.json, config/leaders.json, config/market.json. Writes the staged content.json."""
import hashlib
import json
import os
import re
import subprocess
from datetime import date, timedelta

from cluster_themes import THEME
from execution.utils import paths
from execution.utils.settings import as_of, config, live_sources, week_of, window_days
from execution.utils.textmatch import pattern
from validate_content import check_topic

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SOURCE_NAMES = {"gsc": "search", "reddit": "Reddit", "podcasts": "podcasts", "forums": "forums",
                "trade_press": "trade press", "calls": "customer calls"}
MAX_ATTEMPTS = 3
ARCS_FINISHED = "[fail] every arc is finished. Add chapters to config/leaders.json."


# ---------------------------------------------------------------- choosing

def plan_slots(day, leaders):
    """[(date, leader)] for the coming weeks. The first week is the one after the run."""
    cfg = config("plan")
    monday = week_of(day) + timedelta(days=7)
    dates = [monday + timedelta(days=7 * w + DAYS.index(d)) for w in range(cfg["weeks"]) for d in cfg["post_days"]]
    needed = len(leaders) * cfg["articles_per_leader"]
    if needed > len(dates):
        raise SystemExit(f"[fail] config/plan.json has {len(dates)} posting dates for {needed} articles")
    return [(d, leaders[i % len(leaders)]) for i, d in enumerate(dates[:needed])]


def pick_theme(chapter, intel, used):
    """The cluster id that fits a chapter: most of its keywords in the chapter notes, then least used
    this month, then highest score. None when the pillar has no theme with enough signals."""
    notes = " ".join([chapter["title"], chapter["angle"], chapter["idea"], *chapter["argument"], *chapter["steps"]]).lower()
    options = []
    for cid, c in intel.items():
        if c["pillar"] == chapter["pillar"] and c["total"] >= config("plan")["min_cluster_signals"]:
            hits = len(pattern(tuple(THEME[c["representative_text"]]["keywords"])).findall(notes))
            options.append((-hits, used.get(cid, 0), -c["final"], cid))
    return min(options)[3] if options else None


def this_run():
    """(week, mode) of the plan this run makes."""
    return week_of(as_of()).isoformat(), "live" if live_sources() else "sample"


def current_week():
    """The week of the plan in dist/, or None."""
    published = paths.DIST_DIR / "content.json"
    return json.loads(published.read_text(encoding="utf-8"))["meta"]["week"] if published.exists() else None


def previous_plan(week, mode):
    """Earlier articles, newest run last. They include this week's own, so a re-run finds nothing to do and
    reviewed drafts stay as they are. AEO_REPLACE_PLAN=1 leaves this week's out, to write them again.
    A live run starts afresh over a sample plan, which is invented. A sample run never replaces a live plan."""
    published = paths.DIST_DIR / "content.json"
    if not published.exists():
        return []
    old = json.loads(published.read_text(encoding="utf-8"))
    if old["meta"]["mode"] == "sample" and mode == "live":
        return []
    if old["meta"]["mode"] != mode:
        raise SystemExit("[fail] dist/ holds a live plan. Move it away before a sample run.")
    if old["meta"]["week"] > week:
        raise SystemExit(f"[fail] dist/ holds a later plan ({old['meta']['week']}). Move it away, or set AEO_AS_OF.")
    return old["archive"] + ([] if old["meta"]["week"] == week and os.getenv("AEO_REPLACE_PLAN") == "1" else old["topics"])


def next_plan_week(archive, day, leaders):
    """None when a plan is due. Otherwise the week to wait for: a plan covers several weeks, and a new one
    may not post before the last one has finished."""
    last = max((t["date"] for t in archive), default="")
    if plan_slots(day, leaders)[0][0].isoformat() > last:
        return None
    while plan_slots(day, leaders)[0][0].isoformat() <= last:
        day += timedelta(days=7)
    return week_of(day)


def chapters_done(archive, slug):
    return max([t["arc_step"] for t in archive if t["exec"] == slug], default=0)


# ---------------------------------------------------------------- the brief

def public_questions(cluster, n=3):
    """Real buyer questions, word for word: the first whole one of a usable length in each signal.
    Customer calls are never quoted."""
    out = []
    for s in cluster["signals"]:
        sentences = re.split(r"(?<=[.!?])\s+", s["full"]) if s["src"] != "calls" else []
        q = next((x.strip() for x in sentences if x.strip().endswith("?") and 12 <= len(x.strip()) <= 200), None)
        if q and q not in out:
            out.append(q)
    return out[:n]


def ranked_sources(cluster):
    return sorted(cluster["sources"].items(), key=lambda kv: (-kv[1], kv[0]))


def demand_brief(cluster):
    """The parts of an article's brief that are counted, not written."""
    theme = THEME[cluster["representative_text"]]
    total, questions, sources = cluster["total"], cluster["answer_gap"]["total_questions"], ranked_sources(cluster)
    stage, n_stage = max(cluster["stages"].items(), key=lambda kv: kv[1])
    top_src, top_n = sources[0]
    asks = public_questions(cluster)
    top3 = ", ".join(f"{n} from {SOURCE_NAMES.get(s, s)}" for s, n in sources[:3])
    return {
        "stats": [{"v": str(total), "l": f"signals on {theme['short']}"}, {"v": str(questions), "l": "of them questions"},
                  {"v": str(top_n), "l": f"from {SOURCE_NAMES.get(top_src, top_src)}"},
                  {"v": str(n_stage), "l": f"at the {stage} stage"}],
        "story": f"The theme holds **{total} signals**, including {top3}. **{questions}** are questions and **{n_stage}** "
                 f"sit at the {stage} stage. {cluster['supports']}".strip(),
        "asks": asks,
        "insight": f"{total} signals on {theme['short']}, including {top3}. {questions} are questions.",
    }


def narrative_brief(shift):
    rows = [r for c in shift["cites"] if "chart" in c for r in c["chart"]["rows"]]
    return {
        "stats": ([shift["stat"]] + [{"v": f"{v}%", "l": label.lower()} for label, v in rows])[:3],
        "story": f"Search demand does not reach this topic yet, so the article leads with the market. {shift['summary']}",
        "asks": [],
        "insight": "A narrative article: the story needs this chapter even though few people search for it.",
    }


def choose_citations(shift, turn):
    """Two facts from the pillar's research, rotated so neighbouring articles do not open the same way."""
    n = len(shift["cites"])
    return [shift["cites"][(turn + i) % n] for i in range(min(2, n))]


# ---------------------------------------------------------------- writing

CAVEATS = [
    "One study is not proof. Use it as a reason to check your own numbers.",
    "Your depot may look different, and that is worth knowing too.",
    "I would not hang a target on one survey, but I would ask the same question at home.",
    "Treat that as a prompt and not a benchmark.",
]
COMPANY_LINES = [
    "Northwind works with 1,940 wholesalers, and the ones who enjoy their mornings tend to have settled this first.",
    "None of this needs new software to begin. It needs somebody to own the answer.",
    "Last year our customers planned 6.2 million deliveries with us, and small habits like this one add up quickly.",
    "You can start this with a pen. The tools matter later, once the habit is real.",
]


def sentence(cite, n):
    return f"{cite['sentence']} [{n}]."


def write_offline(ctx):
    """Template stand-in for the writer. It fills a fixed outline, so it reads evenly but not brilliantly."""
    ch, voice, turn = ctx["chapter"], ctx["voice"], ctx["turn"]
    first, second = ctx["citations"][0], ctx["citations"][-1]
    opener = voice["openers"][(ctx["arc_step"] - 1) % len(voice["openers"])]
    if ctx["cluster"]:
        asked = ("When we look at what wholesalers search for and ask in public, the subject of "
                 f"{THEME[ctx['cluster']['representative_text']]['short']} comes up again and again. "
                 "The wording changes. The worry underneath does not.")
    else:
        asked = "Few people type this one into a search box. It comes up in person, usually after the official meeting has ended."
    draft = "\n\n".join([
        f"{opener} {sentence(first, 1)}",
        ch["angle"],
        f"## {ch['idea']}",
        *ch["argument"],
        "## Why it matters now",
        f"{asked} {sentence(second, 2)} {CAVEATS[turn % len(CAVEATS)]}",
        voice["asides"][0],
        "## Where to start this week",
        "\n".join(f"{i}. {step}" for i, step in enumerate(ch["steps"], 1)),
        COMPANY_LINES[turn % len(COMPANY_LINES)],
        ch["question"],
    ])
    return {
        "title": ch["title"], "angle": ch["angle"], "hook": sentence(first, 1).replace(" [1]", ""),
        "thesis": ch["angle"], "draft": draft, "quote": ch["angle"],
        "promo_post": f"{ch['angle']}\n\nI wrote about an idea I call {ch['idea'].lower()}: what it is, why it matters "
                      f"now, and {len(ch['steps'])} things to try this week.\n\nRead the full article: [link]\n\n{ch['question']}",
    }


def build_prompt(ctx, errors):
    """Fill weekly_prompt.md for one article."""
    voice, plan = ctx["voice"], config("plan")
    template = paths.BASE_DIR / "scripts" / "weekly" / "weekly_prompt.md"
    context = "\n\n".join((paths.CONTEXT_DIR / f).read_text(encoding="utf-8")
                          for f in ("business_overview.md", "tone_and_brand.md", "personas.md"))
    fill = {
        "name": voice["name"], "title": voice["title"], "context": context,
        "voice": "\n\n".join(f"### {s['heading']}\n{s['text']}" for s in voice["sections"].values()),
        "chapter": json.dumps(ctx["chapter"], indent=1, ensure_ascii=False),
        "evidence": ctx["brief"]["story"] + "\nQuestions buyers ask: " + "; ".join(ctx["brief"]["asks"] or ["none"]),
        "citations": "\n".join(f"[{i}] {c['fact']} ({c['label']})" for i, c in enumerate(ctx["citations"], 1)),
        "min_words": plan["draft_words"][0], "max_words": plan["draft_words"][1], "quote_max": plan["quote_max_chars"],
        "company_figures": "; ".join(f"{f['figure']} {f['noun']}" for f in config("guardrails")["company_figures"]),
        "previous_errors": "\n## Your last draft was rejected. Fix these\n- " + "\n- ".join(errors) if errors else "",
    }
    # One pass, so a "{{...}}" inside a value is left alone.
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(fill[m.group(1)]), template.read_text(encoding="utf-8"))


def ask_claude(prompt, run=subprocess.run):
    """One answer from Claude through the Claude Code CLI, with no tools."""
    model = os.getenv("AUTHOR_MODEL") or "claude-opus-4-8"
    system = "You are a careful ghostwriter. Follow the brief exactly and return only the JSON object it asks for."
    # The prompt goes in on stdin: it is long, and arguments are visible to other users in the process list.
    r = run(["claude", "-p", "--model", model, "--system-prompt", system, "--tools", ""],
            input=prompt, capture_output=True, text=True, timeout=300, cwd=str(paths.TMP_DIR))
    if r.returncode != 0:
        raise RuntimeError(f"claude exited {r.returncode}")
    m = re.search(r"\{.*\}", r.stdout, re.S)
    return json.loads(m.group(0)) if m else {}


def writer():
    backend = (os.getenv("AUTHOR_BACKEND") or "offline").lower()
    if backend == "claude":
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise SystemExit("[fail] AUTHOR_BACKEND=claude needs ANTHROPIC_API_KEY")
        return backend, lambda ctx, errors: ask_claude(build_prompt(ctx, errors))
    if backend != "offline":
        raise SystemExit(f"[fail] AUTHOR_BACKEND must be offline or claude, not {backend}")
    return backend, lambda ctx, errors: write_offline(ctx)


WRITTEN = ("title", "angle", "hook", "thesis", "draft", "quote", "promo_post")


def assemble(ctx, text):
    """The article record: written fields from the writer, everything else from the plan and the data."""
    c, ch, brief = ctx["cluster"], ctx["chapter"], ctx["brief"]
    pillar = config("pillars")["pillars"][ch["pillar"]]["name"]
    charts = [{"cite": i, **cite["chart"]} for i, cite in enumerate(ctx["citations"], 1) if "chart" in cite]
    return {
        "id": ctx["id"], "week": ctx["week"], "date": ctx["date"], "exec": ctx["leader"]["slug"], "fn": ctx["leader"]["fn"],
        "source": "demand" if c else "narrative", "cid": ctx["cid"], "pillar": ch["pillar"], "arc_step": ctx["arc_step"],
        "title": text["title"], "angle": text["angle"], "hook": text["hook"],
        "fit": f"Chapter {ctx['arc_step']} of {ctx['leader']['name'].split()[0]}'s arc. It backs the pillar '{pillar}'.",
        "whynow": ctx["shift"]["summary"], "insight": brief["insight"], "formats": [config("plan")["format"]],
        "demand": c["breakdown"]["demand"] if c else 0, "signals": c["total"] if c else 0,
        "sources": c["sources"] if c else {},
        "brief": {"thesis": text["thesis"], "stats": brief["stats"], "story": brief["story"], "asks": brief["asks"]},
        "playbook": {"hook": text["hook"], "data": [brief["insight"], *(x["fact"] for x in ctx["citations"])],
                     "narrative": ch["angle"]},
        "draft": text["draft"],
        "citations": [{k: x[k] for k in ("label", "url", "fact")} for x in ctx["citations"]],
        "charts": charts[:config("plan")["max_charts"]],
        "promo": {"post": text["promo_post"], "quote": text["quote"]},
    }


def load_drafts():
    return json.loads(paths.DRAFTS_PATH.read_text(encoding="utf-8")) if paths.DRAFTS_PATH.exists() else {}


def save_drafts(drafts):
    tmp = paths.DRAFTS_PATH.with_suffix(".new")
    tmp.write_text(json.dumps(drafts, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, paths.DRAFTS_PATH)


def forget_drafts(problems):
    """Drop the saved drafts that the final checks named, so the next run writes those again."""
    named = "\n".join(problems).lower()
    save_drafts({slot: d for slot, d in load_drafts().items()
                 if f"{slot}-" not in named and d["text"]["title"].strip().lower() not in named})


def brief_key(ctx, mode):
    """Changes when a saved draft no longer fits: another theme, chapter, voice, rule, source or model.
    The signal counts are left out, because live signals change between runs."""
    prompt = build_prompt({**ctx, "brief": {"story": "", "asks": []}}, [])
    return hashlib.sha256(json.dumps([prompt, ctx["cid"], mode, os.getenv("AUTHOR_MODEL")]).encode()).hexdigest()


def resume_or_write(ctx, write, intel, mode):
    """The saved draft for this article if it still passes, otherwise a new one, saved at once."""
    drafts, key = load_drafts(), brief_key(ctx, mode)
    slot = ctx["id"].rsplit("-", 1)[0]  # leader and chapter, so a rerun in a later week can resume too
    saved = drafts.get(slot)
    if saved and saved["key"] == key:
        try:
            topic = write_article(ctx, lambda _ctx, _errors: saved["text"], intel, attempts=1)
            print(f"  {ctx['id']}: using the draft saved by the last run")
            return topic
        except SystemExit:
            pass  # the rules have changed since
    kept = {}

    def keep(ctx, errors):
        kept["text"] = write(ctx, errors)
        return kept["text"]
    topic = write_article(ctx, keep, intel)
    save_drafts({**drafts, slot: {"key": key, "text": kept["text"]}})
    return topic


def write_article(ctx, write, intel, attempts=MAX_ATTEMPTS):
    errors = []
    for attempt in range(1, attempts + 1):
        try:
            text = write(ctx, errors)
        except (RuntimeError, ValueError, subprocess.SubprocessError) as err:
            errors = [f"no usable answer ({type(err).__name__})"]
            continue
        missing = [k for k in WRITTEN if not isinstance(text.get(k), str) or not text[k].strip()]
        if missing:
            errors = [f"missing field '{k}'" for k in missing]
            continue
        topic = assemble(ctx, text)
        errors = []
        check_topic({**topic, "brief": {**topic["brief"], "field": "added later"}}, intel, errors)
        if not errors:
            return topic
        print(f"  {ctx['id']}: attempt {attempt} rejected, {len(errors)} problem(s)")
    raise SystemExit(f"[fail] {ctx['id']} still breaks the rules after {attempts} attempts:\n  - " + "\n  - ".join(errors))


def main():
    intel = json.loads(paths.INTEL_PATH.read_text(encoding="utf-8"))
    voices = json.loads(paths.VOICES_PATH.read_text(encoding="utf-8"))
    leaders, market = config("leaders")["leaders"], config("market")
    shifts = {s["pillar"]: s for s in market["shifts"]}
    week, mode = this_run()
    archive = previous_plan(week, mode)
    if starts := next_plan_week(archive, as_of(), leaders):
        raise SystemExit(f"[fail] the current plan is still running. The next one starts in the week of {starts}")
    done = {ld["slug"]: chapters_done(archive, ld["slug"]) for ld in leaders}
    backend, write = writer()

    topics, used, finished = [], {}, set()
    for day, leader in plan_slots(as_of(), leaders):
        slug = leader["slug"]
        step = done[slug] + 1
        if step > len(leader["arc"]):
            finished.add(leader["name"])
            continue
        done[slug] = step
        chapter = leader["arc"][step - 1]
        cid = pick_theme(chapter, intel, used)
        if cid:
            used[cid] = used.get(cid, 0) + 1
        shift, cluster = shifts[chapter["pillar"]], intel.get(cid)
        turn = leaders.index(leader) + step - 1
        ctx = {
            "id": f"{slug.split('-')[0]}-ch{step}-{week.replace('-', '')}", "week": week, "date": day.isoformat(),
            "leader": leader, "voice": voices[slug], "chapter": chapter, "arc_step": step, "turn": turn,
            "cid": cid, "cluster": cluster, "shift": shift, "citations": choose_citations(shift, turn),
            "brief": demand_brief(cluster) if cluster else narrative_brief(shift),
        }
        topics.append(write_article(ctx, write, intel) if backend == "offline" else resume_or_write(ctx, write, intel, mode))
    if finished:
        print(f"  [note] arc finished, write new chapters in config/leaders.json: {', '.join(sorted(finished))}")
    if not topics:
        raise SystemExit(ARCS_FINISHED)

    content = {
        "meta": {"week": week, "month": date.fromisoformat(topics[0]["date"]).strftime("%B %Y"), "mode": mode,
                 "generated_on": as_of().isoformat(), "window_days": window_days(), "author": backend},
        "market": {"shifts": [{**{k: s[k] for k in ("pillar", "title", "summary", "stat")},
                               "cites": [{k: x[k] for k in ("label", "url", "fact")} for x in s["cites"]]}
                              for s in market["shifts"]]},
        "topics": topics, "archive": archive,
    }
    paths.CONTENT_PATH.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok]   content.json: {len(topics)} articles ({backend} writer), {len(archive)} earlier")


if __name__ == "__main__":
    main()
