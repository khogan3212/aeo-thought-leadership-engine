#!/usr/bin/env python3
"""Build voices.json from the voice profiles in context/voices/.

The review page shows this as each leader's voice guide, and the writer reads it. The context files
stay the source of truth and are never written by a run."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils import paths  # noqa: E402

SRC = paths.CONTEXT_DIR / "voices"
# Section heading (lowercased prefix) -> stable key the page renders by.
KEYS = [("role", "role"), ("narrative territory", "territory"), ("voice & tone", "tone"),
        ("stylistic markers", "markers"), ("cautions", "cautions"), ("personal interests", "interests")]


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    meta, key = {}, None
    for line in m.group(1).splitlines():
        item = re.match(r"^\s+-\s+(.*)", line)
        if item and isinstance(meta.get(key), list):
            meta[key].append(item.group(1).strip())
        elif ":" in line and not item:
            key, val = (part.strip() for part in line.split(":", 1))
            meta[key] = val or []
    return meta, text[m.end():]


def markers(text, kind):
    return re.findall(rf"^- {kind}:\s*(.+)$", text, re.M)


def build(path):
    meta, body = frontmatter(path.read_text(encoding="utf-8"))
    sections = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        head, _, text = chunk.partition("\n")
        key = next((k for prefix, k in KEYS if head.lower().startswith(prefix)), None)
        if key:
            sections[key] = {"heading": head.strip(), "text": text.strip()}
    style = sections.get("markers", {}).get("text", "")
    return {"slug": meta.get("slug") or path.stem, "name": meta.get("name", ""), "title": meta.get("title", ""),
            "status": meta.get("voice_status", ""),
            "sources": [s for s in meta.get("sources") or [] if s.startswith("https://")],
            "openers": markers(style, "opener"), "asides": markers(style, "aside"), "sections": sections}


def main():
    paths.ensure_dirs()
    voices = {v["slug"]: v for v in (build(p) for p in sorted(SRC.glob("*.md")))}
    paths.VOICES_PATH.write_text(json.dumps(voices, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok]   voices.json: {len(voices)} voices")


if __name__ == "__main__":
    main()
