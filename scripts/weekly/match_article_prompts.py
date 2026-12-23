#!/usr/bin/env python3
"""Attach to every article the tracked AI prompt closest to its subject, with who the answers name.

Overwrites brief.ai / brief.field on the staged content.json, so it is safe to re-run."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils import paths  # noqa: E402
from execution.utils.settings import config  # noqa: E402

TOP_RIVALS = 3


def words(text):
    return set(re.findall(r"[a-z]{4,}", (text or "").lower()))


def best_prompt(topic, prompts):
    measured = [p for p in prompts if p["status"] != "suggested"]
    about = words(topic["title"]) | words(topic["angle"]) | words(topic["brief"]["thesis"]) | words(topic["draft"])
    return max(measured, key=lambda p: (len(words(p["prompt"]) & about), p["answers"], p["prompt"]), default=None)


def attach(topic, intel):
    brief = topic["brief"]
    brief.pop("ai", None)
    brief.pop("field", None)
    p = best_prompt(topic, intel[topic["cid"]]["prompts"]) if topic["cid"] else None
    if not p:
        brief["field"] = ("No tracked AI prompt covers this theme yet." if topic["cid"]
                          else "This is a narrative article, so there is no theme to track.")
        return False
    rivals = sorted(p["competitors"].items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_RIVALS]
    brief["ai"] = {"q": p["prompt"], "n": p["answers"], "p": p["platforms"], "when": p["window"], "status": p["status"],
                   "rows": [[config("competitors")["brand"]["name"], p["brand"]], *map(list, rivals)]}
    return True


def main():
    content = json.loads(paths.CONTENT_PATH.read_text(encoding="utf-8"))
    intel = json.loads(paths.INTEL_PATH.read_text(encoding="utf-8"))
    n = sum(attach(t, intel) for t in content["topics"])
    paths.CONTENT_PATH.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok]   AI prompts: {n} of {len(content['topics'])} articles have a measured prompt")


if __name__ == "__main__":
    main()
