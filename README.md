# AEO thought leadership

This pipeline reads what buyers ask in public and in sales calls, sorts it into themes, scores the themes, and turns the best ones into a month of articles for company leaders. AEO stands for answer engine optimisation: getting named when people ask AI assistants for advice.

It is a working pipeline with the company taken out. Northwind, a maker of planning software for food wholesalers, is invented. So are its leaders, competitors, customers, research, signals and every number.

## Run it

You need Python 3.11 or later and bash. The sample run needs no keys, and makes no network calls.

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./scripts/weekly/run_weekly.sh
```

Open `dist/review.html`. It is one file with no outside requests. Reviewers can filter the plan, read each draft with its evidence, approve it or ask for changes, and download their reviews. Reviews are kept in the browser only.

To run the tests:

```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## How it works

`run_weekly.sh` runs these steps in order and stops at the first failure.

| Step | What it does |
| --- | --- |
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
- **Nothing is published until it passes.** `validate_content.py` checks each article: length, sources, figures that trace to a source, no competitor names, no internal terms. `audit_plan.py` checks that articles, themes and evidence agree. If either fails, `dist/` keeps the last good run.
- **Call wording stays private.** Calls appear only as an anonymous line or as a count. The audit fails if original call text reaches the output.
- **Each leader has a story arc** of four chapters in `config/leaders.json`. A run writes two chapters per leader. The next month's run writes the other two and keeps the earlier articles. After that you add chapters.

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

A live run uses today's date. The sample run uses 2 June 2025; set `AEO_AS_OF` to change it. To move the sample plan on a month, run it with `AEO_AS_OF=2025-06-30 SIGNAL_WINDOW_DAYS=70`.

The live paths are tested against saved invented responses and fakes. They have not been run against the real services in this version, so try one connector at a time.

## Make it yours

Everything specific to the company is in `config/` and `context/`. Start with `themes.json`, `competitors.json`, `leaders.json` and `market.json`. The scoring weights in `scoring.json` are made up and need tuning on your own data. `scripts/make_samples.py` writes the sample signals.

## What was left out

The original also had paid and vendor-specific connectors, exports to Google Docs and Sheets, a hosted version of the review page with shared comments, promo images, a scheduled job and an older dashboard. They were tied to private accounts or had been replaced.
