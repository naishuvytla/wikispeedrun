"""F4 evaluation: 15 injected faults, planning agent vs a simple agent with no plan.

Offline and deterministic: a small fake Wikipedia graph, and a rule-based chooser
(takes the planned waypoint when it is on the page, otherwise the first listed
link) standing in for Gemini, so the only difference between the two systems is
the agent's planning and replanning code.
  5 tool failures   reading a page's links raises an API error
  5 timeouts        reading a page's links times out after retries
  5 bad data        red link, disambiguation page, empty page, redirect loop, made-up pick
Both systems keep the same backtracking and link checks.

    python eval/fault_cases.py      # writes results/f4_fault_cases.jsonl and results/f4_summary.md
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from fakes import FakeGraph  # noqa: E402
from wikiagent.agent import Agent, Config  # noqa: E402
from wikiagent.ranking import Ranker  # noqa: E402


class RuleChooser:
    """Waypoint if it is on the page, else the first candidate; plan = ['Hub']."""
    name = "llm"

    def __init__(self, fake_pick=None, hub="Hub"):
        self.calls, self.fake_pick, self.hub = 0, fake_pick, hub

    def choose(self, ctx):
        self.calls += 1
        if self.fake_pick:  # bad-data case: the model answers with a link that is not there
            pick, self.fake_pick = self.fake_pick, None
            return pick, "made-up pick"
        titles = [c["title"] for c in ctx["candidates"]]
        if ctx.get("waypoint") in titles:
            return ctx["waypoint"], "waypoint"
        return titles[0], "first listed"

    def plan(self, start, target, summary):
        self.calls += 1
        self.plans = getattr(self, "plans", 0) + 1
        return ([self.hub], "this hub is close to the target") if self.plans == 1 else \
            (["Bridge"], "Hub failed, so go through Bridge")


def world(trap):
    # The planned hub is the faulty page, so the plan itself fails and must be redone.
    # A chooser with no plan takes the first listed link and wanders through Alpha.
    return {"Start": ["Alpha", trap, "Bridge"], "Alpha": ["Beta", "Gamma"], "Beta": ["Delta"],
            "Gamma": ["Delta"], "Delta": ["Start"], trap: ["Near"], "Near": ["Target"],
            "Bridge": ["Span"], "Span": ["Target"], "Target": []}


def cases():
    out = []
    for i in range(5):
        trap = f"Broken{i}"
        out.append(("tool failure", trap, dict(fail={trap}), None))
    for i in range(5):
        trap = f"Slow{i}"
        out.append(("timeout", trap, dict(fail={trap}), None))
    out.append(("bad data: red link", "Missing", dict(missing={"Missing"}), None))
    out.append(("bad data: disambiguation", "Mercury", dict(disambiguation={"Mercury"}), None))
    out.append(("bad data: empty page", "Stub", {}, None))
    out.append(("bad data: redirect loop", "Loop", dict(redirects={"Loop": "Start"}), None))
    out.append(("bad data: made-up pick", "Trap", dict(fail={"Trap"}), "Free Gift Card Page"))
    return out


def run(kind, trap, opts, fake, plan):
    links = world(trap)
    if kind == "bad data: empty page":
        links[trap] = []
    g = FakeGraph(links, **opts)
    agent = Agent(g, Ranker(), RuleChooser(fake, hub=trap), Config(click_limit=12, plan=plan, replan=plan))
    r = agent.run("Start", "Target")
    return {"status": r.status, "clicks": r.clicks, "backtracks": r.backtracks, "path": r.path,
            "replans": sum(e["kind"] == "replan" for e in r.trace), "events": r.events}


def main():
    rows = []
    for n, (kind, trap, opts, fake) in enumerate(cases(), 1):
        for system, plan in (("plan + replan", True), ("no plan", False)):
            res = run(kind, trap, opts, fake, plan)
            rows.append({"case": f"fault-{n:02d}", "fault": kind, "system": system, **res})
    Path("results").mkdir(exist_ok=True)
    Path("results/f4_fault_cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    lines = ["# F4 fault cases (offline, 15 faults)", "",
             "| Fault | Plan + replan: reached | clicks | No plan: reached | clicks |", "|---|---|---|---|---|"]
    for n in range(1, 16):
        a, b = [r for r in rows if r["case"] == f"fault-{n:02d}"]
        lines.append(f"| {a['fault']} | {a['status'] == 'reached'} | {a['clicks']} | {b['status'] == 'reached'} | {b['clicks']} |")
    for system in ("plan + replan", "no plan"):
        rs = [r for r in rows if r["system"] == system]
        lines.append(f"\n{system}: reached {sum(r['status'] == 'reached' for r in rs)}/15, "
                     f"mean clicks {sum(r['clicks'] for r in rs) / 15:.1f}, replans {sum(r['replans'] for r in rs)}")
    Path("results/f4_summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
