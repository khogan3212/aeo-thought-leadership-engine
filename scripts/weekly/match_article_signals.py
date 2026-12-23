#!/usr/bin/env python3
"""Pick, for every article, the signals in its theme that relate to that article specifically.

Deterministic: TF-IDF cosine between each signal and the article's own angle. Signals that contain one of
the brief's buyer questions always count. Keeps the best matches above a floor, within a minimum and a
maximum (config/plan.json), and writes their keys to topic["signal_keys"].

Key = signal url and text. The page uses the same rule."""
import json
import math
import pathlib
import re
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from execution.utils import paths  # noqa: E402
from execution.utils.settings import config  # noqa: E402

STOP = set("""the and but for with from are was were been being its this that these those you your our they their them
she his her does did doing have has had not than too very can will just should would could about into over under more
most less other such only own same also how what why when where which who whom whose all any both each few some here
there then once again further off new get got make made way use using used like really thing things want need know see
say said going dont isnt https http www com""".split())


def toks(s):
    w = [x for x in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(x) > 2 and x not in STOP]
    return w + [f"{a}_{b}" for a, b in zip(w, w[1:])]


def key(s):
    return f'{s.get("url") or ""}|{s["text"]}'  # two questions from one post share a url


class Tfidf:
    def __init__(self, docs):
        self.n = len(docs)
        self.df = Counter(t for d in docs for t in set(d))

    def vec(self, ts):
        v = {t: (1 + math.log(c)) * (math.log((self.n + 1) / (self.df[t] + 1)) + 1) for t, c in Counter(ts).items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {t: x / norm for t, x in v.items()}

    def sim(self, a, b):
        return sum(x * b.get(t, 0) for t, x in a.items())


def pick_signals(topic, cluster, model, cfg):
    asks = topic["brief"]["asks"]
    about = model.vec(toks(" ".join([topic["title"]] * 2 + [topic["angle"], topic["draft"]] + asks * 2)))
    scored = []
    for s in cluster["signals"]:
        score = model.sim(model.vec(toks(s["full"])), about)
        if any(q.lower() in s["full"].lower() for q in asks):
            score += 1
        scored.append((-score, key(s)))
    ranked = list(dict.fromkeys(k for _, k in sorted(scored)))
    above = sum(1 for neg, _ in scored if -neg >= cfg["floor"])
    return ranked[:max(cfg["min_keep"], min(above, cfg["max_keep"]))]


def main():
    content = json.loads(paths.CONTENT_PATH.read_text(encoding="utf-8"))
    intel = json.loads(paths.INTEL_PATH.read_text(encoding="utf-8"))
    model, cfg = Tfidf([toks(s["full"]) for c in intel.values() for s in c["signals"]]), config("plan")["signal_match"]
    for t in content["topics"]:
        t["signal_keys"] = pick_signals(t, intel[t["cid"]], model, cfg) if t["cid"] else []
    paths.CONTENT_PATH.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok]   evidence: {sum(len(t['signal_keys']) for t in content['topics'])} signals across "
          f"{len(content['topics'])} articles")


if __name__ == "__main__":
    main()
