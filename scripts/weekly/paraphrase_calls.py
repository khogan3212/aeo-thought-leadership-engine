#!/usr/bin/env python3
"""Turn customer-call signals into anonymous one-line buyer statements the page can show.

Calls carry names, companies and verbatim quotes, so the review page never shows call text. This writes,
per call signal in a theme, one plain sentence of what the customer asked or worried about, or null.

With GOOGLE_API_KEY Gemini writes the sentence and a filter drops lines with common signs of a name:
digits, links, brands we know, and any capital letter after the first. It cannot spot a name written in
small letters or a description that gives the customer away, so read the lines before sharing the page.
Without a key an offline stand-in uses the fixed sentence for the theme in config/themes.json.

Writes .tmp/call_paraphrases.json {signal_id: {"text", "kind", "by"} | null}. Model answers are kept
between runs, stand-in answers are rebuilt."""
import json
import re

from cluster_themes import THEME
from execution.utils import gemini, paths
from execution.utils.settings import config
from execution.utils.textmatch import is_question, names_any

BATCH = 20
UNSAFE = re.compile(r"\d|[$£€@]|https?://")
PROMPT = """You turn excerpts from sales calls into anonymous buyer signals for a marketing team.
For each excerpt, decide if it contains the CUSTOMER's own question, need or concern. If yes, rewrite it as
ONE plain sentence (max 25 words) that captures what they asked or worried about. Rules:
- No people's names, company names, brand or product names, places, dates, budgets or other numbers, job
  titles, or anything that could identify the customer.
- Start with "A" or "An" and write it from the buyer's side, e.g. "A wholesaler asked how to plan around
  late orders." Use no other capital letters.
- kind is "question" if they asked something, otherwise "concern".
If the excerpt is the seller talking, logistics, small talk, or too vague, return null for it.
Return ONLY JSON: {"<id>": {"text": "...", "kind": "question"|"concern"} or null, ...}

Excerpts:
"""


def is_safe(text):
    cfg = config("competitors")
    brands = {c["name"]: c["pattern"] for c in cfg["competitors"] + [cfg["brand"]]}
    anonymous = re.match(r"An? ", text) and not any(ch.isupper() for ch in text[1:])
    return bool(anonymous) and len(text.split()) <= 30 and not UNSAFE.search(text) and not names_any(text, brands)


def offline_paraphrase(signal, theme):
    """Stand-in for the model: says only which theme the call touched, never what was said."""
    kind = "question" if is_question(signal["content"]) else "concern"
    return {"text": THEME[theme][f"buyer_{kind}"], "kind": kind, "by": "offline"}


def model_paraphrases(batch, api=None):
    """{signal_id: result} for the signals the model answered. A failed call answers for none of them,
    so those signals are tried again next time."""
    body = "\n".join(f'[{s["signal_id"]}] {s["content"][:700]}' for s in batch)
    got = gemini.generate_json(PROMPT + body, config={"response_mime_type": "application/json", "temperature": 0.2},
                               api=api)
    out = {}
    for s in batch if isinstance(got, dict) else []:
        if s["signal_id"] not in got:
            continue
        v = got[s["signal_id"]]
        text = v.get("text", "").strip() if isinstance(v, dict) and isinstance(v.get("text"), str) else ""
        kind = "question" if text and v.get("kind") == "question" else "concern"
        out[s["signal_id"]] = {"text": text, "kind": kind, "by": "gemini"} if text and is_safe(text) else None
    return out


def main():
    clusters = json.loads(paths.CLUSTERS_PATH.read_text(encoding="utf-8"))
    calls = [(s, c["representative_text"]) for c in clusters if c["pillar"] is not None
             for s in c["signals"] if s["source_name"] == "calls"]
    done = {}
    if gemini.available():
        if paths.PARAPHRASES_PATH.exists():
            old = json.loads(paths.PARAPHRASES_PATH.read_text(encoding="utf-8"))
            done = {k: v for k, v in old.items() if v is None or (v["by"] == "gemini" and is_safe(v["text"]))}
        todo = [s for s, _ in calls if s["signal_id"] not in done]
        for i in range(0, len(todo), BATCH):
            done |= model_paraphrases(todo[i:i + BATCH])
    else:
        done = {s["signal_id"]: offline_paraphrase(s, theme) for s, theme in calls}
    paths.PARAPHRASES_PATH.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"[ok]   call paraphrases: {sum(1 for v in done.values() if v)} of {len(calls)} calls can be shown "
          f"({'gemini' if gemini.available() else 'offline stand-in'})")


if __name__ == "__main__":
    main()
