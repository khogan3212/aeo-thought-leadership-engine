"""
Sample-only sources: forums, trade press, customer calls and the AI-visibility snapshot.

The production versions of these depend on paid accounts, so this project ships only the
mapping from a source's record to the shared schema, fed by invented files in samples/raw.
"""
from execution.ingest.common import sample_json, sha256_id
from execution.normalize.normalize_signal_schema import normalize_signal
from execution.utils.db import insert_signals
from execution.utils.summarize import summarize_and_write
from execution.utils.textmatch import is_question


def forum_signal(r):
    question = is_question(r["title"])
    return {"signal_id": sha256_id(f"forum::{r['link']}"),
            "signal_type": "forum_question" if question else "forum_discussion",
            "content": f"{r['title']} {r.get('body', '')}".strip(), "source_type": "industry_forum",
            "source_name": "forums", "date": r["posted"], "url": r["link"], "weight": 1.5 if question else 1.0,
            "metadata": {"title": r["title"], "post_score": r.get("score", 0), "comments": r.get("answers", 0)}}


def press_signal(r):
    return {"signal_id": sha256_id(f"press::{r['link']}"), "signal_type": "industry_coverage",
            "content": f"{r['headline']}. {r['summary']}", "source_type": "trade_press",
            "source_name": "trade_press", "date": r["published"], "url": r["link"], "weight": 1.0,
            "metadata": {"title": r["headline"], "publication": r["publication"]}}


def call_signal(r):
    # No speaker, company or link: the text itself never reaches the page (see paraphrase_calls.py).
    return {"signal_id": sha256_id(f"call::{r['call_id']}::{r['line']}"), "signal_type": "sales_call_signal",
            "content": r["excerpt"], "source_type": "customer_call", "source_name": "calls",
            "date": r["held_on"], "weight": 1.0, "metadata": {"call_title": r["title"]}}


def visibility_signal(r):
    return {"signal_id": sha256_id(f"ai::{r['window']}::{r['prompt']}"), "signal_type": "ai_visibility",
            "content": r["prompt"], "source_type": "ai_visibility", "source_name": "ai_visibility",
            "date": r["window"].split("..")[1], "weight": None,
            "metadata": {k: r[k] for k in ("window", "answers", "platforms", "brand_share", "competitors", "branded")}}


def run():
    written = summarize_and_write([forum_signal(r) for r in sample_json("forums.json")], "forum post")
    written += summarize_and_write([press_signal(r) for r in sample_json("trade_press.json")], "trade press article")
    # Calls and tracked prompts keep their exact wording: later steps depend on it.
    written += insert_signals([normalize_signal(call_signal(r)) for r in sample_json("calls.json")])
    written += insert_signals([normalize_signal(visibility_signal(r)) for r in sample_json("ai_visibility.json")])
    print(f"[ingest_samples] Signals written: {written}")
    return written


if __name__ == "__main__":
    run()
