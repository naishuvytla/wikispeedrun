"""F7 analysis: where an agent run's time goes, by step type, from saved traces.

Each trace event has a timestamp `t` (seconds since the run started). The time
between an event and the one before it is charged to the work that event ends:
  start       resolve titles, target summary, backlinks (setup)
  plan        the planning model call
  step        fetch a page's links and rank them (Wikipedia + ranking)
  click       the model's pick and resolving the landing page (or a free direct click)
  backtrack / skip / done   bookkeeping
No new runs: reads results/test_primary_llm.jsonl.

    python eval/latency_by_step.py
"""
import json
import statistics
from collections import defaultdict
from pathlib import Path

rows = [json.loads(x) for x in Path("results/test_primary_llm.jsonl").read_text().splitlines()]
total = defaultdict(float); count = defaultdict(int)
for r in rows:
    prev = 0.0
    for e in r["trace"]:
        kind = e["kind"]
        if kind == "click" and e.get("reason") == "direct link to target":
            kind = "click (direct, no model)"
        elif kind == "click":
            kind = "click (model pick)"
        total[kind] += e["t"] - prev; count[kind] += 1; prev = e["t"]
all_time = sum(total.values())
lines = ["# F7: latency by step type (25 test runs, final agent)", "",
         "| Step | Count | Total s | Mean s | Share of time |", "|---|---|---|---|---|"]
for k in sorted(total, key=lambda k: -total[k]):
    lines.append(f"| {k} | {count[k]} | {total[k]:.0f} | {total[k] / count[k]:.2f} | {100 * total[k] / all_time:.0f}% |")
calls = sum(r["model_calls"] for r in rows); tin = sum(r["input_tokens"] for r in rows); tout = sum(r["output_tokens"] for r in rows)
lines += ["", f"Model calls: {calls} ({calls / len(rows):.1f} per run), {tin:,} input and {tout:,} output tokens "
          f"({tin / calls:,.0f} in / {tout / calls:,.0f} out per call). Tokens are logged per run, not per call, so "
          "plan and pick calls share one average. At list price that is "
          f"${(tin * 0.30 + tout * 2.50) / 1e6 / calls:.5f} per model call.",
          "Wikipedia requests: " + f"{sum(r['wiki_requests'] for r in rows)} total, "
          f"{statistics.mean(r['wiki_requests'] for r in rows):.1f} per run (free)."]
Path("results/f7_latency_by_step.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
