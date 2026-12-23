# AEO thought leadership

**[Open a sample plan](https://khogan3212.github.io/aeo-thought-leadership-engine/sample-plan.html)**

![A month of planned articles, each with the signals behind it](images/screenshot.png)

This pipeline reads what buyers ask in public and in sales calls, sorts it into themes, scores the themes, and turns the best ones into a month of articles for company leaders. AEO stands for answer engine optimisation: getting named when people ask AI assistants for advice.

It is a working pipeline with the company taken out. Northwind, a maker of planning software for food wholesalers, is invented. So are its leaders, competitors, customers, research, signals and every number.

## Run it

You need Python 3.11 or later and bash. The sample run needs no keys, and makes no network calls.

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./scripts/weekly/run_weekly.sh
```

Open `dist/review.html`. It is one file with no outside requests. Reviewers can filter the plan, read each draft with its evidence, approve it or ask for changes, and download their reviews. Reviews are kept in the browser only. Each belongs to the exact text it was made on, so an article that is written again starts unreviewed.

Running it again changes nothing while that plan is current. After you edit the samples or the config, use `AEO_REPLACE_PLAN=1 ./scripts/weekly/run_weekly.sh`.

To run the tests:

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## How it works

`run_weekly.sh` runs these steps in order and stops at the first failure.

| Step | What it does |
| --- | --- |
| `preflight.py` | Checks that a new plan is due and that the settings work, before anything is collected or paid for |
| `pipeline.py` | Collects signals, puts them in one shape, stores them in SQLite, sorts them into themes and scores the themes |
| `build_voices.py` | Reads each leader's voice guide |
| `paraphrase_calls.py` | Turns customer call lines into anonymous one-line versions |
| `build_intel.py` | Builds the page for each theme |
| `author_plan.py` | Picks a theme for each article slot and writes the article |
| `match_article_prompts.py` | Attaches the closest measured AI prompt |
| `match_article_signals.py` | Attaches the signals closest to each article |
| `render.py` | Validates, audits, builds the page, then publishes to `dist/` |

Some design choices worth knowing:

- **Themes are rules, not a model.** `config/themes.json` holds keywords per theme, so a result can be explained and repeated. `python -m execution.clustering.cluster_signals` gives a second opinion by grouping on embeddings.
- **Nothing is published until it passes.** `validate_content.py` checks each article: length, sources, no competitor names, no internal terms, and that every number written in digits appears in a cited fact. That covers the title, angle, hook, thesis, draft and promo post. It matches numbers, not meaning, and it does not see numbers spelled out in words, so a person still needs to read the drafts. `audit_plan.py` checks that articles, themes and evidence agree. If either fails, `dist/` keeps the last good run.
- **Call wording is kept off the page.** Calls appear only as a one-line paraphrase or as a count. The audit fails if seven words in a row from a call turn up in an article or a call line. When Gemini writes the paraphrase, a filter drops lines with digits, links, known brands or a capital letter after the first. It can miss a name in small letters, so read those lines before you share the page.
- **Each leader has a story arc** of four chapters in `config/leaders.json`. A run writes two chapters per leader. The next plan writes the other two and keeps the earlier articles. After that you add chapters.
- **A plan covers four weeks.** You can schedule `run_weekly.sh` every week. It makes a new plan when the current one is about to end, and otherwise says when the next is due and changes nothing. That includes a second run in the same week, unless you set `AEO_REPLACE_PLAN=1`.
- **A failed draft does not waste the others.** Drafts from Claude are saved in `.tmp/drafts.json` as they pass. If one fails, nothing is published, and the next run reuses the saved ones that still fit. They are deleted once the plan is published.

## What is real and what is a stand-in

| Part | Sample run | Live |
| --- | --- | --- |
| Reddit, Google Search Console, podcasts | Invented files in `samples/raw` | Real connectors, off by default |
| Forums, trade press, calls, AI visibility | Invented files | Not included. `ingest_samples.py` shows the shape to map to |
| Summaries, theme relevance, call paraphrases, embeddings | Simple rules, labelled as stand-ins | Gemini |
| Article drafts | Filled in from a template in the leader's config | Claude, through the Claude Code CLI |
| AI prompt test runs | Skipped | Gemini with Google Search (`test_prompts.py`) |

The template drafts show the format and pass the checks. They are not examples of what Claude writes.

## Run it live

Copy `.env.example` to `.env`, fill in what you need, and run `.venv/bin/pip install -r requirements-live.txt`.

- `AEO_LIVE_SOURCES=reddit,gsc,podcasts` turns connectors on. Podcasts need no key.
- `GOOGLE_API_KEY` turns on Gemini. Signal text, including call lines, is then sent to Google.
- `AUTHOR_BACKEND=claude` and `ANTHROPIC_API_KEY` turn on Claude for the drafts. It needs the `claude` command.

A live run uses today's date. The sample run uses 2 June 2025; set `AEO_AS_OF` to change it. The first live run replaces a sample plan in `dist/`. A sample run will not replace a live one.

Each run looks at the last 35 days; `SIGNAL_WINDOW_DAYS` changes that. Every source has a limit in `config/sources.json`, and the run prints a `[warn]` line when it drops signals. Raise the limit then: nothing is collected again until the next plan is due, about four weeks later, and by then most of the dropped signals are too old. On Reddit the limit is shared fairly between keywords.

To move the sample plan on a month, run it with `AEO_AS_OF=2025-06-30 SIGNAL_WINDOW_DAYS=70`.

The live paths are tested against saved invented responses and fakes. They have not been run against the real services in this version, so try one connector at a time.

## Make it yours

Everything specific to the company is in `config/` and `context/`. Start with `themes.json`, `competitors.json`, `leaders.json` and `market.json`. The scoring weights in `scoring.json` are made up and need tuning on your own data. `scripts/make_samples.py` writes the sample signals.

## What was left out

The original also had paid and vendor-specific connectors, exports to Google Docs and Sheets, a hosted version of the review page with shared comments, promo images, a scheduled job and an older dashboard. They were tied to private accounts or had been replaced.
