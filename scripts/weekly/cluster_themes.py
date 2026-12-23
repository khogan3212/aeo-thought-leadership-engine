"""Theme rules shared by cluster_claude.py (signals) and build_intel.py (tracked AI prompts):
one definition of which cluster, and so which pillar, a piece of text supports.

The rules live in config/themes.json. They are ordered from specific to broad and the first match
wins. A theme with needs_context also needs a word from our market in the text, so general talk
about shifts or forecasts can't slip in on one keyword."""
import pathlib
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils.settings import config  # noqa: E402
from execution.utils.textmatch import clean, matches  # noqa: E402

THEMES = config("themes")["themes"]
UNMAPPED = config("themes")["unmapped"]
THEME_PILLAR = {t["name"]: t["pillar"] for t in THEMES}
THEME = {t["name"]: t for t in THEMES}


def latin_share(text):
    letters = [ch for ch in text if unicodedata.category(ch).startswith("L")]
    return sum(1 for ch in letters if ord(ch) < 0x250) / len(letters) if letters else 1.0


def is_noise(text):
    return latin_share(text or "") < 0.8 or matches(text, config("themes")["noise_terms"])


def assign(text, src=None):
    """The theme a text supports, or UNMAPPED."""
    low = clean(text)
    for rule in config("themes")["reviewed"]:  # a person read these and corrected the keyword rules
        if clean(rule["contains"]) in low:
            return rule["theme"] if rule["theme"] in THEME else UNMAPPED
    if is_noise(text):
        return UNMAPPED
    # Someone who found our site through search is already in our market.
    in_market = src == "gsc" or matches(text, config("themes")["context_terms"])
    for theme in THEMES:
        if matches(text, theme["keywords"]) and (in_market or not theme["needs_context"]):
            return theme["name"]
    return UNMAPPED
