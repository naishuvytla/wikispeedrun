"""Turn saved per-case results into the numbers the write-up reports.

Reads results/test_primary_*.jsonl and results/test_repeats_*.jsonl (written by
eval/run_eval.py). Makes no model or Wikipedia calls.

    python eval/stats.py            # writes results/summary.md and results/summary.json

Reports, per system: pass rate with a 95% Wilson interval; paired outcome counts
against the baseline; a 95% paired-bootstrap interval (10,000 resamples of whole
case pairs) for the pass-rate difference; mean and p95 latency; tokens and
estimated cost per task; the repeat-sample spread; and failures by stop reason.
"""
import json
import math
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

RESULTS = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
AGENT, BASELINE = "llm", "baseline"
# List price for gemini-3.5-flash-lite, standard paid tier, per 1M tokens (Google AI for
# Developers pricing page, checked 2026-12-01). Our runs used the free tier, so actual spend was $0.
PRICE_IN, PRICE_OUT = 0.30, 2.50
SEED, RESAMPLES = 1990, 10_000


def load(pattern):
    rows = []
    for f in sorted(RESULTS.glob(pattern)):
        rows += [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def p95(xs):
    """Nearest-rank 95th percentile. With ~25 runs this is close to the slowest run."""
    xs = sorted(xs)
    return xs[max(0, math.ceil(0.95 * len(xs)) - 1)] if xs else float("nan")


def bootstrap_diff(pairs):
    rng = random.Random(SEED)
    n, diffs = len(pairs), []
    for _ in range(RESAMPLES):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        diffs.append(sum(a - b for a, b in sample) / n)
    diffs.sort()
    return diffs[int(0.025 * RESAMPLES)], diffs[int(0.975 * RESAMPLES) - 1]


def pct(x):
    return f"{100 * x:.1f}%"


def main():
    primary, repeats = load("test_primary*.jsonl"), load("test_repeats*.jsonl")
    if not primary:
        sys.exit(f"No results in {RESULTS}/test_primary_*.jsonl yet.")
    by_sys = {}
    for r in primary:
        by_sys.setdefault(r["system"], {})[r["case_id"]] = r
    systems = [s for s in (AGENT, "llm_noplan", BASELINE) if s in by_sys]
    out, md = {"systems": {}}, ["# Test-set results", ""]

    md += ["Primary runs: one per case per system. Pass = the code-only checker accepts the path "
           "(starts and ends right, every hop is a real link, no loops, at most 12 clicks).", "",
           "| System | Cases | Passed | Pass rate | 95% Wilson CI | Mean hops (passes) | Mean latency | p95 latency | Mean model calls | Mean tokens in / out | Est. cost per task |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in systems:
        rows = list(by_sys[s].values())
        n, k = len(rows), sum(r["correct"] for r in rows)
        lo, hi = wilson(k, n)
        secs = [r["seconds"] for r in rows]
        hops = [r["hops"] for r in rows if r["correct"]]
        tin = statistics.mean(r["input_tokens"] for r in rows)
        tout = statistics.mean(r["output_tokens"] for r in rows)
        cost = (tin * PRICE_IN + tout * PRICE_OUT) / 1e6
        calls = statistics.mean(r["model_calls"] for r in rows)
        stops = Counter(r["status"] if not r["correct"] else "passed" for r in rows)
        out["systems"][s] = dict(cases=n, passed=k, rate=k / n, wilson95=[lo, hi],
                                 mean_hops_passes=statistics.mean(hops) if hops else None,
                                 mean_seconds=statistics.mean(secs), p95_seconds=p95(secs),
                                 mean_model_calls=calls, mean_input_tokens=tin, mean_output_tokens=tout,
                                 est_cost_per_task_usd=cost, outcomes=dict(stops),
                                 model_ids=sorted({r["model_id"] for r in rows if r["model_id"]}))
        hops_txt = f"{statistics.mean(hops):.2f}" if hops else "n/a"
        md.append(f"| {s} | {n} | {k} | {pct(k / n)} | {pct(lo)} to {pct(hi)} | {hops_txt} | "
                  f"{statistics.mean(secs):.1f}s | {p95(secs):.1f}s | {calls:.1f} | "
                  f"{tin:,.0f} / {tout:,.0f} | ${cost:.5f} |")

    if AGENT in by_sys and BASELINE in by_sys:
        ids = sorted(set(by_sys[AGENT]) & set(by_sys[BASELINE]))
        pairs = [(int(by_sys[AGENT][i]["correct"]), int(by_sys[BASELINE][i]["correct"])) for i in ids]
        cnt = Counter(pairs)
        diff = sum(a - b for a, b in pairs) / len(pairs)
        lo, hi = bootstrap_diff(pairs)
        verdict = "inconclusive (interval includes 0)" if lo <= 0 <= hi else (
            "agent better" if lo > 0 else "baseline better")
        out["paired"] = dict(cases=len(ids), both_pass=cnt[(1, 1)], agent_only=cnt[(1, 0)],
                             baseline_only=cnt[(0, 1)], both_fail=cnt[(0, 0)],
                             diff=diff, bootstrap95=[lo, hi], resamples=RESAMPLES, seed=SEED,
                             verdict=verdict)
        md += ["", "## Agent vs baseline, paired by case", "",
               "| Both pass | Agent only | Baseline only | Both fail | Pass-rate difference | 95% paired bootstrap CI | Reading |",
               "|---|---|---|---|---|---|---|",
               f"| {cnt[(1, 1)]} | {cnt[(1, 0)]} | {cnt[(0, 1)]} | {cnt[(0, 0)]} | {diff * 100:+.1f} pts | "
               f"{lo * 100:+.1f} to {hi * 100:+.1f} pts | {verdict} |", "",
               f"Bootstrap: {RESAMPLES:,} resamples of whole case pairs, seed {SEED}."]

    md += ["", "## Every case", "", "| Case | Start → Target | " + " | ".join(systems) + " |",
           "|---|---|" + "---|" * len(systems)]
    for cid in sorted(by_sys[systems[0]]):
        r0 = by_sys[systems[0]][cid]
        cells = []
        for s in systems:
            r = by_sys[s].get(cid)
            cells.append("missing" if r is None else
                         (f"pass, {r['hops']} hops, {r['seconds']:.0f}s" if r["correct"]
                          else f"fail ({r['reason']}), {r['seconds']:.0f}s"))
        md.append(f"| {cid} | {r0['start']} → {r0['target']} | " + " | ".join(cells) + " |")

    if repeats:
        md += ["", "## Repeat sample (kept out of the pass rates above)", "",
               "Each listed case run 3 more times per system.", "",
               "| System | Case | Passes / runs | Hops per run | Seconds per run |", "|---|---|---|---|---|"]
        rep = {}
        for r in repeats:
            rep.setdefault((r["system"], r["case_id"]), []).append(r)
        out["repeats"] = []
        for (s, cid), rows in sorted(rep.items()):
            rows.sort(key=lambda r: r["repeat"])
            k = sum(r["correct"] for r in rows)
            secs = [r["seconds"] for r in rows]
            out["repeats"].append(dict(system=s, case=cid, passes=k, runs=len(rows),
                                       hops=[r["hops"] for r in rows], seconds=secs))
            md.append(f"| {s} | {cid} | {k} / {len(rows)} | {', '.join(str(r['hops']) for r in rows)} | "
                      f"{', '.join(f'{x:.0f}' for x in secs)} |")
        for s in systems:
            secs = [r["seconds"] for r in repeats if r["system"] == s]
            if secs:
                md.append(f"\n{s}: repeat latency {min(secs):.0f}s to {max(secs):.0f}s, "
                          f"stdev {statistics.pstdev(secs):.1f}s over {len(secs)} runs.")

    md += ["", "## How these numbers were measured", "",
           "- Latency: wall-clock time of one `Agent.run` call, from resolving the titles to the final stop. "
           "It includes Wikipedia requests, page-cache hits, retries, and Gemini rate-limit pacing "
           "(at least 4 s between Gemini calls). Checking the path afterwards is not included.",
           f"- Cost: mean input tokens × ${PRICE_IN}/1M + mean output tokens × ${PRICE_OUT}/1M "
           "(gemini-3.5-flash-lite list price, Google, checked 2026-12-01). Embedding calls are not "
           "token-counted by our client, so their cost is not included. Actual spend: $0 (free tier).",
           "- p95: nearest-rank on the primary runs. With 25 cases it is close to the slowest run; "
           "treat it as a sample estimate."]
    (RESULTS / "summary.md").write_text("\n".join(md) + "\n")
    (RESULTS / "summary.json").write_text(json.dumps(out, indent=2))
    print("\n".join(md))


if __name__ == "__main__":
    main()
