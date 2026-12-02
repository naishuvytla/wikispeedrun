"""One comparison script for every system: final agent, baseline, feature-off variants.

Resumable: each finished (system, case, repeat) row is appended to the output
file at once, so a run can be stopped and continued. Rows already present are
skipped.

    python eval/run_eval.py cases/test.jsonl results/test_primary.jsonl
    python eval/run_eval.py cases/test.jsonl results/test_repeats.jsonl --repeats 3 --ids test-01,test-02,...
    python eval/run_eval.py cases/dev.jsonl results/dev_primary.jsonl --systems llm,llm_noplan,baseline

Options:
    --systems   comma list from: llm (final agent), llm_noplan, baseline  (default llm,baseline)
    --repeats   runs per case per system (default 1 = one primary run)
    --ids       only these case ids
    --budget    stop starting new runs after this many seconds (default: no limit)
    --cache     page cache path (default data/cache.sqlite)
"""
import argparse
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wikiagent import golden  # noqa: E402
from wikiagent.agent import Agent, Config, GreedyBaseline, LLMChooser  # noqa: E402
from wikiagent.cache import PageCache  # noqa: E402
from wikiagent.checker import score_case  # noqa: E402
from wikiagent.ranking import Ranker  # noqa: E402
from wikiagent.wikipedia import WikipediaGraph  # noqa: E402

SYSTEMS = {
    "llm": {"agent": "llm", "plan": True, "about": "final agent: Gemini + ranking + waypoint plan"},
    "llm_noplan": {"agent": "llm", "plan": False, "about": "final agent with planning turned off"},
    "baseline": {"agent": "baseline", "plan": False,
                 "about": "greedy: always click the top-ranked link (same tools, no model)"},
}
CLICK_LIMIT = 12


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def run_one(system, case, cache_path):
    spec = SYSTEMS[system]
    cache = PageCache(cache_path)
    graph = WikipediaGraph(cache, max_requests_per_run=150)
    llm = None
    if spec["agent"] == "llm":
        from wikiagent.llm import Gemini
        llm = Gemini()
        chooser = LLMChooser(llm, golden.format_samples(golden.load()))
    else:
        chooser = GreedyBaseline()
    agent = Agent(graph, Ranker(llm, cache), chooser,
                  Config(click_limit=CLICK_LIMIT, plan=spec["plan"]))
    wall = time.monotonic()
    result = agent.run(case["start"], case["target"])
    out = result.to_dict()
    graph.pin_touched()  # keep the pages this case used, so it replays the same
    correct, reason = score_case(case, out, graph, CLICK_LIMIT)
    return {
        "system": system, "case_id": case["id"], "start": case["start"], "target": case["target"],
        "correct": correct, "reason": reason, "status": out["status"],
        "hops": len(out["hops"]), "path": out["path"], "hop_reasons": [h["reason"] for h in out["hops"]],
        "backtracks": out["backtracks"], "plan": out["plan"],
        "seconds": out["seconds"], "wall_seconds": round(time.monotonic() - wall, 2),
        "model_calls": out["model_calls"],
        "input_tokens": llm.input_tokens if llm else 0,
        "output_tokens": llm.output_tokens if llm else 0,
        "embed_calls": llm.embed_calls if llm else 0,
        "model_id": llm.model_version if llm else None,
        "model_requested": llm.model if llm else None,
        "temperature": 0 if llm else None,
        "wiki_requests": graph.requests_this_run,
        "cache": cache.stats(),
        "events": out["events"] + ([llm.switched] if llm and llm.switched else []),
        "trace": out["trace"],
        "model_calls_log": llm.call_log if llm else [],   # F7: per-call tokens and latency
        "tool_calls_log": getattr(graph, "call_log", []),  # F7: per-request latency
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases"); ap.add_argument("out")
    ap.add_argument("--systems", default="llm,baseline")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--ids", default="")
    ap.add_argument("--budget", type=float, default=0)
    ap.add_argument("--cache", default="data/cache.sqlite")
    a = ap.parse_args()

    cases = [json.loads(x) for x in Path(a.cases).read_text().splitlines() if x.strip()]
    if a.ids:
        keep = a.ids.split(",")
        cases = [c for c in cases if c["id"] in keep]
    golden.assert_no_leak(golden.load(verified_only=False), cases)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line); done.add((r["system"], r["case_id"], r["repeat"]))

    t0, sha = time.monotonic(), commit()
    for system in a.systems.split(","):
        for case in cases:
            for rep in range(1, a.repeats + 1):
                if (system, case["id"], rep) in done:
                    continue
                if a.budget and time.monotonic() - t0 > a.budget:
                    print("time budget used; run again to continue"); return
                row = run_one(system, case, a.cache)
                row.update(repeat=rep, commit=sha, run_date=datetime.now(timezone.utc).isoformat(),
                           click_limit=CLICK_LIMIT, python=platform.python_version())
                with out.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                print(f"{system:10s} {case['id']} r{rep}  {'PASS' if row['correct'] else 'FAIL'}  "
                      f"{row['hops']} hops  {row['seconds']}s  {row['reason']}  {' > '.join(row['path'])}")
    print("ALL DONE")


if __name__ == "__main__":
    main()
