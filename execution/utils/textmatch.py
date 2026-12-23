"""Keyword matching shared by the theme rules, the scorers and the connectors."""
import re
from functools import lru_cache


def clean(text):
    """Lower-case and straighten apostrophes so "don’t" and "don't" match the same rule."""
    return (text or "").lower().replace("&#39;", "'").replace("’", "'")


@lru_cache(maxsize=None)
def pattern(terms):
    """One regex for a tuple of terms. Whole words, unless a term ends in * (word beginning)."""
    parts = []
    for term in terms:
        stem = term.lower()
        prefix = stem.endswith("*")
        body = r"\s+".join(re.escape(w) for w in stem.rstrip("*").split())
        parts.append(body + (r"\w*" if prefix else r"(?!\w)"))
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + ")") if parts else re.compile(r"(?!)")


def matches(text, terms):
    return bool(pattern(tuple(terms)).search(clean(text)))


QUESTION_WORDS = {"how", "what", "why", "when", "where", "which", "who", "does", "do", "can", "should", "is", "are"}


def is_question(text):
    text = clean(text).strip()
    if "?" in text:
        return True
    first = re.match(r"[a-z]+", text)
    return bool(first and first.group(0) in QUESTION_WORDS)


def numbers_in(text):
    """Every number in a text as a plain string: "1,940" -> "1940", "18%" -> "18"."""
    return {n.replace(",", "") for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text or "")}


def names_any(text, patterns):
    """Labels from {label: regex} found in the text."""
    return [label for label, rx in patterns.items() if re.search(rx, text or "", re.I)]
