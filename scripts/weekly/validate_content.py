#!/usr/bin/env python3
"""The gate. Nothing reaches dist/ unless this passes.

Checks each article on its own: required fields, brief, length, citations, charts, promo copy, competitor
names, internal terms, and figures that nobody can trace. The figure check compares numbers written in
digits. It cannot tell whether a number is used for the right thing, or see one spelled out in words. audit_plan.py checks them against each other.

Usage: python scripts/weekly/validate_content.py [content.json]
Exit 0 = publishable. Exit 1 = do not publish (problems printed)."""
import json
import pathlib
import re
import sys
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils import paths  # noqa: E402
from execution.utils.settings import config  # noqa: E402
from execution.utils.textmatch import clean, names_any, numbers_in  # noqa: E402

TOPIC_KEYS = ["id", "week", "date", "exec", "fn", "source", "title", "angle", "hook", "formats", "fit", "brief",
              "playbook", "draft", "citations", "promo"]
UNITS = ("%", " min", "")
# Digits that are not claims: citation markers, list numbers, clock times and quarters.
NOT_CLAIMS = re.compile(r"\[\d+\]|^\s*\d+[.)]\s|\b\d{1,2}(:\d\d)?\s?[ap]m\b|\bQ[1-4]\b|\bB2[BC]\b", re.I | re.M)


def words(s):
    return len(re.findall(r"[A-Za-z0-9][\w'’,.-]*", s or ""))


def markers(draft):
    return {int(x) for x in re.findall(r"\[(\d+)\]", draft)}


def check_public_text(text, tag, errs):
    """Rules for anything that goes out under a leader's name."""
    rivals = {c["name"]: c["pattern"] for c in config("competitors")["competitors"]}
    for name in names_any(text, rivals):
        errs.append(f"{tag} names a competitor ('{name}')")
    for term in config("guardrails")["internal_terms"]:
        if term in clean(text):
            errs.append(f"{tag} exposes an internal term ('{term}')")
    if re.search(r"\b\d{1,3}\s?(%|percent) of (the )?(ai )?(answers|responses)\b", text, re.I) or \
            re.search(r"\b(appears?|appeared|named|cited|mentioned|recommended) in \d{1,3}\s?(%|percent)", text, re.I):
        errs.append(f"{tag} seems to disclose an AI-answer share")
    if re.search("[—–]", text):
        errs.append(f"{tag} has an em or en dash")


def check_brief(t, tid, errs):
    b, (lo, hi) = t["brief"], config("plan")["stats_range"]
    for k in ("thesis", "story"):
        if not b.get(k):
            errs.append(f"{tid}: brief.{k} missing")
    stats = b.get("stats") or []
    if not lo <= len(stats) <= hi or any(not s.get("v") or not s.get("l") for s in stats):
        errs.append(f"{tid}: brief.stats needs {lo}-{hi} items with v and l")
    ai = b.get("ai")
    if not ai:
        if not b.get("field"):
            errs.append(f"{tid}: brief.ai is empty, so brief.field must say why")
        return
    brand, rows = config("competitors")["brand"]["name"], ai.get("rows") or []
    if not ai.get("q") or not isinstance(ai.get("n"), int) or not ai.get("when"):
        errs.append(f"{tid}: brief.ai needs q, integer n and when")
    if not any(r[0] == brand for r in rows):
        errs.append(f"{tid}: brief.ai rows must include {brand}")
    if any(not isinstance(r[1], int) or not 0 <= r[1] <= 100 for r in rows):
        errs.append(f"{tid}: brief.ai row values must be integers 0-100")


def check_draft(t, tid, errs):
    plan, draft, cites = config("plan"), t["draft"], t["citations"]
    n, (lo, hi) = words(draft), plan["draft_words"]
    if not lo <= n <= hi:
        errs.append(f"{tid}: draft is {n} words (want {lo}-{hi})")
    if "?" not in draft[-200:]:
        errs.append(f"{tid}: draft must end with a question")
    if len(cites) < plan["min_citations"]:
        errs.append(f"{tid}: needs at least {plan['min_citations']} cited sources")
    refs, have = markers(draft), set(range(1, len(cites) + 1))
    if refs - have:
        errs.append(f"{tid}: citation marker out of range {sorted(refs - have)} for {len(cites)} sources")
    if have - refs:
        errs.append(f"{tid}: sources never cited in the draft: {sorted(have - refs)}")
    for c in cites:
        if not (c.get("url") or "").startswith("https://") or not c.get("label") or not c.get("fact"):
            errs.append(f"{tid}: citation needs label, https url and fact: {c.get('label') or c}")
    for name, text in (("title", t["title"]), ("angle", t["angle"]), ("hook", t["hook"]),
                       ("thesis", t["brief"].get("thesis") or ""), ("draft", draft)):
        check_public_text(text, f"{tid}: {name}", errs)
        check_figures(text, cites, f"{tid}: {name}", errs)


def check_figures(text, cites, tag, errs):
    """Every figure must come from a cited fact, or be an allowed company figure next to its noun."""
    for f in config("guardrails")["company_figures"]:
        near = lambda m: text[max(0, m.start() - 60):m.end() + 60]  # noqa: E731
        found = list(re.finditer(rf"(?<!\d){re.escape(f['figure'])}(?!\d)", text))
        if any(f["noun"] not in near(m) for m in found):
            errs.append(f"{tag}: company figure '{f['figure']}' is not next to '{f['noun']}'")
        for m in reversed(found):
            text = text[:m.start()] + text[m.end():]
    known = numbers_in(" ".join(c.get("fact") or "" for c in cites))
    for n in sorted(numbers_in(NOT_CLAIMS.sub(" ", text)) - known):
        errs.append(f"{tag}: figure {n} is not in a cited fact or the company figures")


def check_charts(t, tid, errs):
    """Charts are shared as images, so every bar must be a figure in the one citation the chart names."""
    plan, cites, charts = config("plan"), t["citations"], t.get("charts") or []
    if len(charts) > plan["max_charts"]:
        errs.append(f"{tid}: at most {plan['max_charts']} charts per article")
    for n, ch in enumerate(charts, 1):
        tag = f"{tid}: chart {n}"
        if ch.get("type") not in ("bar", "column"):
            errs.append(f"{tag}: type must be bar or column")
        if ch.get("unit") not in UNITS:
            errs.append(f"{tag}: unit must be one of {UNITS}")
        if not ch.get("title"):
            errs.append(f"{tag}: missing title")
        cite, rows, (lo, hi) = ch.get("cite"), ch.get("rows") or [], plan["chart_rows"]
        if not isinstance(cite, int) or not 1 <= cite <= len(cites):
            errs.append(f"{tag}: cite must point at one of the {len(cites)} citations")
            continue
        if not lo <= len(rows) <= hi:
            errs.append(f"{tag}: needs {lo}-{hi} rows")
        known = numbers_in(cites[cite - 1].get("fact"))
        for r in rows:
            if len(r) != 2 or not isinstance(r[0], str) or not isinstance(r[1], (int, float)) or r[1] < 0:
                errs.append(f"{tag}: bad row {r}")
            elif str(r[1]) not in known:
                errs.append(f"{tag}: value {r[1]} is not in citation [{cite}]'s recorded fact")
        if ch.get("hl") is not None and not (isinstance(ch["hl"], int) and 0 <= ch["hl"] < len(rows)):
            errs.append(f"{tag}: hl must be a row index")
        labels = [str(r[0]) for r in rows if r]
        check_public_text(" ".join([ch.get("title") or "", ch.get("subtitle") or "", *labels]), tag, errs)


def check_promo(t, tid, errs):
    post, quote = t["promo"].get("post") or "", t["promo"].get("quote") or ""
    limit = config("plan")["quote_max_chars"]
    if not quote or quote not in t["draft"] or len(quote) > limit or "[" in quote or "\n" in quote:
        errs.append(f"{tid}: promo.quote must be copied word for word from the draft, {limit} characters or fewer, "
                    "with no citation marker")
    if "Read the full article: [link]" not in post:
        errs.append(f"{tid}: promo.post must say 'Read the full article: [link]'")
    check_public_text(post, f"{tid}: promo", errs)
    known = numbers_in(t["draft"] + " " + " ".join(c.get("fact") or "" for c in t["citations"]))
    for n in sorted(numbers_in(post) - known):
        errs.append(f"{tid}: promo figure {n} is not in the article or its citations")


def check_topic(t, intel, errs, strict=True):
    """Append every problem with one article to errs. Archived articles get the short check."""
    tid, before = t.get("id", "?"), len(errs)
    for k in TOPIC_KEYS:
        if t.get(k) in (None, "", [], {}):
            errs.append(f"{tid}: missing '{k}'")
    leaders = {ld["slug"]: len(ld["arc"]) for ld in config("leaders")["leaders"]}
    if t.get("exec") not in leaders:
        errs.append(f"{tid}: unknown leader '{t.get('exec')}'")
    if t.get("source") not in ("demand", "narrative"):
        errs.append(f"{tid}: source must be demand or narrative")
    if not strict:
        return
    if t.get("source") == "demand" and t.get("cid") not in intel:
        errs.append(f"{tid}: theme {t.get('cid')} is not in intel.json")
    if t.get("source") == "narrative" and t.get("cid"):
        errs.append(f"{tid}: a narrative article has no theme")
    if t.get("pillar") not in range(len(config("pillars")["pillars"])):
        errs.append(f"{tid}: pillar must be the index of a narrative pillar")
    if t.get("arc_step") not in range(1, leaders.get(t.get("exec"), 0) + 1):
        errs.append(f"{tid}: arc_step must be a chapter of the leader's arc, counted from 1")
    try:
        date.fromisoformat(t.get("date") or "")
    except ValueError:
        errs.append(f"{tid}: date must be an ISO date")
    if t.get("formats") != [config("plan")["format"]]:
        errs.append(f"{tid}: formats must be [\"{config('plan')['format']}\"]")
    if any("missing '" in e for e in errs[before:]):
        return  # the checks below need every field
    if not t["playbook"].get("hook") or len(t["playbook"].get("data") or []) < 2 or not t["playbook"].get("narrative"):
        errs.append(f"{tid}: playbook needs hook, data (2 or more) and narrative")
    check_brief(t, tid, errs)
    check_draft(t, tid, errs)
    check_charts(t, tid, errs)
    check_promo(t, tid, errs)


def check_market(market, errs):
    shifts = (market or {}).get("shifts") or []
    covered = {s.get("pillar") for s in shifts}
    for i, p in enumerate(config("pillars")["pillars"]):
        if i not in covered:
            errs.append(f"market: no research for the pillar '{p['name']}'")
    for i, sh in enumerate(shifts, 1):
        if not (sh.get("title") or "").strip() or not (sh.get("summary") or "").strip():
            errs.append(f"market shift {i}: needs title and summary")
        if not sh.get("cites"):
            errs.append(f"market shift {i}: needs at least one citation")
        for c in sh.get("cites") or []:
            if not (c.get("url") or "").startswith("https://") or not c.get("label") or not c.get("fact"):
                errs.append(f"market shift {i}: citation needs label, https url and fact")
            check_public_text(f"{c.get('label')} {c.get('fact')}", f"market shift {i}", errs)


def check_content(content, intel):
    errs = []
    meta, topics, archive = content.get("meta") or {}, content.get("topics") or [], content.get("archive") or []
    try:
        if date.fromisoformat(meta.get("week") or "").weekday():
            errs.append(f"meta.week {meta['week']} is not a Monday")
    except ValueError:
        errs.append("meta.week must be an ISO date")
    lo, hi = config("plan")["topics_range"]
    if not lo <= len(topics) <= hi:
        errs.append(f"expected {lo}-{hi} articles, got {len(topics)}")
    ids = [t.get("id") for t in topics + archive]
    if dupes := sorted({str(i) for i in ids if ids.count(i) > 1}):
        errs.append(f"duplicate article ids: {dupes}")
    for t in topics:
        check_topic(t, intel, errs)
    for t in archive:
        check_topic(t, intel, errs, strict=False)
    check_market(content.get("market"), errs)
    return errs


def main(path):
    return 1 if problems(path) else 0


def problems(path):
    """Print and return every problem."""
    try:
        content = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        intel = json.loads(paths.INTEL_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        print(f"[fail] cannot read the content: {err}")
        return [str(err)]
    errs = check_content(content, intel)
    if errs:
        print(f"[fail] validate: {len(errs)} problem(s)")
        for e in errs:
            print("  -", e)
        return errs
    print(f"[ok]   validate: {len(content['topics'])} articles, {len(content['archive'])} earlier")
    return []


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else paths.CONTENT_PATH))
