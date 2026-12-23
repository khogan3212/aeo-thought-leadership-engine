"""
Shared summarisation for signal ingestion.

Batch-summarises raw signal text into one sentence with Gemini and keeps the original in
metadata.source_quote. Without GOOGLE_API_KEY an offline stand-in keeps the first sentences.
"""
import re

from execution.normalize.normalize_signal_schema import normalize_signal
from execution.utils import gemini
from execution.utils.db import insert_signals

BATCH = 50
OFFLINE_MAX = 200


def offline_summary(text):
    """Stand-in for the model: whole sentences from the start of the text, up to 200 characters."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= OFFLINE_MAX:
        return text
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(sentence) + 1 > OFFLINE_MAX:
            break
        out = f"{out} {sentence}".strip()
    return out or text[:OFFLINE_MAX].rsplit(" ", 1)[0] + "…"


def summarize_batch(texts, context_hint="signal", api=None):
    """One summary per text, in order. Anything the model skips falls back to the stand-in."""
    if not (api or gemini.available()):
        return [offline_summary(t) for t in texts]
    out = []
    for i in range(0, len(texts), BATCH):
        batch = texts[i:i + BATCH]
        numbered = "\n".join(f'{j + 1}. "{t[:500]}"' for j, t in enumerate(batch))
        prompt = f"""Summarize each {context_hint} into a single concise sentence (15-25 words) that captures the key insight, question, or topic being discussed. Keep questions as questions.

Texts:
{numbered}

Return ONLY a JSON array of strings, one summary per text, in the same order:
["summary 1", "summary 2", ...]"""
        got = gemini.generate_json(prompt, api=api)
        # A list of the wrong length cannot be matched to its texts, so none of it is used.
        if not isinstance(got, list) or len(got) != len(batch):
            got = [None] * len(batch)
        out.extend(s.strip() if isinstance(s, str) and s.strip() else offline_summary(t)
                   for s, t in zip(got, batch))
    return out


def summarize_and_write(signals, context_hint="signal"):
    """Keep the original text, replace content with its summary, normalise and store."""
    texts = [s["content"] for s in signals]
    rows = []
    for signal, original, summary in zip(signals, texts, summarize_batch(texts, context_hint)):
        meta = {**(signal.get("metadata") or {})}
        meta.setdefault("source_quote", original)
        rows.append(normalize_signal({**signal, "content": summary, "metadata": meta}))
    return insert_signals(rows)
