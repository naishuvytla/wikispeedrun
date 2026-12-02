# Wikipedia Speedrun Agent

An LLM agent that plays the [Wikipedia Game](https://en.wikipedia.org/wiki/Wikipedia:Wiki_Game): given a start article and a target article, it reaches the target by clicking only real links, within 12 clicks. Every click is checked in code, so the agent can't make up a hop.

**On 25 random, held-out article pairs, the agent reached the target 24 times. A no-model baseline reached it 9 times.**

| | Final agent | Baseline (no model) |
|---|---|---|
| Pass rate | **96%** (24/25) | 36% (9/25) |
| 95% Wilson interval | 80.5% to 99.3% | 20.2% to 55.5% |
| Mean clicks when it passes | 6.5 | 6.8 |
| Mean / p95 latency | 32.7 s / 51.2 s | 27.8 s / 38.2 s |
| Est. cost per task | $0.0016 | $0 |

Paired by case, the agent is ahead by **+60 points (95% bootstrap interval +40 to +80)**: it solved 15 cases the baseline couldn't, and the baseline solved none the agent missed. Full results: [`results/summary.md`](results/summary.md).

Built by Naishu Vytla for CIS 1990 (Introduction to Designing LLM Agents), University of Pennsylvania, Fall 2026.

---

## Contents

- [Quick start](#quick-start)
- [Live demo](#live-demo)
- [How it works](#how-it-works)
- [Evaluation](#evaluation)
- [Project layout](#project-layout)
- [Limitations](#limitations)

## Quick start

Requires Python 3.10+ and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/naishuvytla/wikispeedrun.git
cd wikispeedrun
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Put your keys in a `.env` file (it is gitignored) and load them:

```bash
# .env
GEMINI_API_KEY=your_key
WIKI_CONTACT=your_email      # Wikimedia asks API users for a contact
```

```bash
set -a && source .env && set +a
```

Run the agent once:

```bash
python -m wikiagent run "Philadelphia" "Benjamin Franklin"
```

It prints the path, the reason for each click, and the stop status, and saves the full run to `runs/`.

## Live demo

```bash
python -m wikiagent demo        # opens http://localhost:8000
```

**Wikipedia view** (`/`): the real article fills the page and the agent works in a sidebar.

- Pick a target (or press **Shuffle**), then **Start speedrun**.
- On each page, the links the agent is weighing light up in the article. Blue is a candidate, green links straight to the target.
- A cursor scrolls to the chosen link, highlights it, and clicks through to the next article. The sidebar shows the plan, the ranked links, and Gemini's reason for each click.
- When the run ends, click any page in the path to reopen it with the clicked link highlighted.

**Race view** (`/dashboard`): the agent and the baseline run side by side on the same pair.

## How it works

![Data and tool flow](docs/flow.png)

1. **Resolve** both titles, following redirects. An ambiguous title (like "Mercury") or a missing one stops right away with 0 clicks.
2. **Read the target**: its 3-sentence summary and up to 500 pages that link to it.
3. **Take sure wins in code.** If the current page links to the target, click it. No model call.
4. **Plan** once: Gemini names 1 or 2 waypoint hubs. Code keeps only real articles.
5. **Rank** every link on the page. Links that point at the target come first, then the next waypoint, then similarity to the target.
6. **Choose**: Gemini gets the top 30 and returns one link and a reason as JSON, at temperature 0.
7. **Verify**: code checks the link is really on the page. A made-up pick is rejected and the model is asked again.
8. **Click** and repeat. Red links, ambiguous pages, and visited pages are skipped, and a dead end backs up one page.
9. **Stop** at the target, 12 clicks, 40 model calls, or 150 Wikipedia requests. A code-only checker then scores the path.

**Tools**

| Tool | Source | Used for |
|---|---|---|
| Resolve title | MediaWiki Action API | redirects, disambiguation, missing pages |
| Page links | MediaWiki Action API | the choices on each page |
| Target summary | MediaWiki Action API | tells the model what the target is |
| Backlinks | MediaWiki Action API | marks links that point straight at the target |
| Link chooser and planner | Gemini (`gemini-flash-latest`, falls back to `gemini-flash-lite-latest`) | picks one link per step, writes the plan |
| Embeddings | Gemini (`gemini-embedding-001`) | similarity ranking, with word overlap as the fallback |

**Design choices**

- **The model only chooses; code does the rest.** Direct links, disambiguation, link checks, loop checks, and scoring are all code, so a hallucinated hop is impossible.
- **Rank before asking.** Big pages have 2,000+ links, so only the top 30 go into the prompt.
- **A link to the target beats the plan.** In dev, the plan once pulled the agent away from a 2-click route. Now any link to the target overrides the waypoint.
- **Built for the free tier.** When the main model is overloaded, the client switches to the lite model and remembers that for 10 minutes. When embeddings are rate-limited, ranking falls back to word overlap instead of failing the run.
- **Page cache.** SQLite, capped at 200 MB, oldest pages dropped first, eval pages pinned so results replay the same.

## Evaluation

```bash
python eval/run_eval.py cases/test.jsonl results/test_primary.jsonl --systems llm,baseline
python eval/stats.py            # writes results/summary.md
pytest -q                       # 51 offline tests, no network or keys needed
```

`run_eval.py` is one script for every system (`llm`, `llm_noplan`, `baseline`). It saves each run as soon as it finishes, so a stopped eval resumes where it left off.

**Protocol**

- **Dev set** (`cases/dev.jsonl`, 13 cases): hand-picked pairs used while building and tuning. Every system scored 13/13, which is why the test set is random and harder.
- **Test set** (`cases/test.jsonl`, 25 cases): random pairs from Wikipedia's random-article API, sampled once by [`eval/make_test_cases.py`](eval/make_test_cases.py) after the design froze. The start has 30+ links and the target has 100+ incoming links; nothing else is filtered.
- **Baseline**: same tools, ranking, limits, and cache, but always clicks the top-ranked link with no model. Since the ranking already puts links to the target first, it is the strongest simple alternative.
- **Grading**: code only ([`wikiagent/checker.py`](wikiagent/checker.py)), no LLM judge. A run passes if it starts and ends at the right articles, every hop is a real link that lands where it says, there are no loops, and it stays within 12 clicks.
- **Runs**: one primary run per case per system, plus 3 repeats on 5 cases (agent 15/15, baseline 0/15), kept out of the pass rates.
- **Statistics**: 95% Wilson intervals, paired outcome counts, and a paired bootstrap (10,000 resamples) for the difference.
- **Saved per run**: path, reasons, score, status, latency, tokens, model ID, temperature, commit, and the full step trace, in [`results/`](results/).

**What the results show**

- The agent's gain comes from the model's choices. On Dec 1 the embedding API was rate-limited for the whole test run, so both systems ranked links by word overlap.
- The agent uses world knowledge to head for the right region or field. For example, New Hampshire Route 13 → 2007 Ryedale District Council election went North Yorkshire → Ryedale District → Ryedale District Council elections and reached the target in 6 clicks. The baseline ran out of clicks near Yorkshire.
- The baseline fails by getting stuck in chains of similar pages ("Life imprisonment in Canada → Albania → Australia...").
- The agent's one miss was Kita Kita → Kivu shrew: it drifted into general biology pages and never found a page linking to "Shrew".
- Planning did not help on the dev set (27 clicks with the plan vs 23 without).

## Project layout

```
wikiagent/
  agent.py        agent loop, planning, link choice, backtracking, tracing
  wikipedia.py    MediaWiki API tools with retries and a request budget
  llm.py          Gemini client: JSON output, embeddings, retries, model fallback
  ranking.py      link ranking (embeddings or word overlap)
  cache.py        bounded SQLite page cache
  checker.py      code-only path checker
  demo.py         local web server for the live demo
  viewer.html     Wikipedia view
  demo.html       race view
eval/             test-set sampler, eval runner, statistics
cases/            dev.jsonl (13 tuning cases), test.jsonl (25 held-out cases)
results/          per-run results and summary.md
golden/           verified example searches used as few-shot prompts
docs/             flow diagram
tests/            offline tests with fake Wikipedia and Gemini responses
```

## Limitations

- 25 test cases is a small sample, so the intervals are wide.
- "Link" means any link on the page, including references and navboxes. The Wiki Game only allows links in the article text, so a person can't always follow the agent's path.
- Test runs used the lite model and word-overlap ranking because of free-tier limits on Dec 1.
- Not built yet: replanning when the agent stops making progress, memory across runs, and comparing paths to the true shortest path.
