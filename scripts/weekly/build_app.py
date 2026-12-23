#!/usr/bin/env python3
"""Generate the review page: one HTML file with its data inside, so it opens from disk with no server."""
import json
import pathlib

from assemble_full import assemble
from execution.utils import paths

TEMPLATE = pathlib.Path(__file__).with_name("review_template.html")
SLOT = "__SEED__"


def embed(obj):
    # JSON inside <script>: escape "<" so no signal text can close the tag.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def main():
    html = TEMPLATE.read_text(encoding="utf-8")
    if html.count(SLOT) != 1:
        raise SystemExit(f"[fail] {TEMPLATE.name} must contain {SLOT} exactly once")
    paths.PAGE_PATH.write_text(html.replace(SLOT, embed(assemble())), encoding="utf-8")
    print(f"[ok]   review page built ({paths.PAGE_PATH.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
