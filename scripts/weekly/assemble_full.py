#!/usr/bin/env python3
"""Assemble everything the review page shows into one object."""
import json

import build_intel
from cluster_themes import UNMAPPED
from execution.utils import paths
from execution.utils.settings import config


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def assemble():
    content, intel = read(paths.CONTENT_PATH), read(paths.INTEL_PATH)
    signals = [{**s, "cid": cid} for cid, c in intel.items() for s in c["signals"]]
    signals += [{**s, "cid": None} for s in build_intel.unmapped_signals()]
    signals.sort(key=lambda s: (s["date"], s["text"]), reverse=True)
    pillars = config("pillars")
    return {
        "meta": content["meta"], "brand": config("competitors")["brand"]["name"], "unmapped": UNMAPPED,
        "narrative": {k: pillars[k] for k in ("shift", "promise", "storyline", "pillars")},
        "market": content["market"]["shifts"],
        "leaders": [{"slug": ld["slug"], "name": ld["name"], "title": ld["title"],
                     "arc": [{"title": c["title"], "pillar": c["pillar"]} for c in ld["arc"]]}
                    for ld in config("leaders")["leaders"]],
        "voices": read(paths.VOICES_PATH), "topics": content["topics"], "archive": content["archive"],
        # A list, best first: the page must not depend on object key order.
        "themes": [{"cid": cid, **{k: v for k, v in c.items() if k != "signals"}} for cid, c in intel.items()],
        "signals": signals,
    }
