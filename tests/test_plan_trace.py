"""Waypoint planning, tracing, disambiguation order, and model fallback."""
from fakes import FakeGraph, FakeResponse, FakeSession, ScriptedChooser
from wikiagent.agent import Agent, Config, likely_meanings
from wikiagent.checker import check
from wikiagent.llm import Gemini
from wikiagent.ranking import Ranker

WORLD = {
    "Start": ["Hub", "Noise", "Other"],
    "Hub": ["Start", "Near"],
    "Near": ["Target"],
    "Noise": ["Start"],
    "Other": ["Start"],
    "Target": [],
}


class PlanningChooser(ScriptedChooser):
    def __init__(self, picks, waypoints):
        super().__init__(picks)
        self.waypoints = waypoints

    def plan(self, start, target, summary):
        self.calls += 1
        return self.waypoints, "scripted plan"


def test_plan_keeps_only_real_waypoints_and_marks_them():
    g = FakeGraph(WORLD)
    chooser = PlanningChooser(["Hub", "Near"], ["Hub", "Made Up Page", "Target"])
    r = Agent(g, Ranker(), chooser).run("Start", "Target")
    assert r.plan == ["Hub"]  # fake page and the target itself are dropped
    assert chooser.seen[0]["waypoint"] == "Hub"
    assert chooser.seen[0]["candidates"][0]["title"] == "Hub"
    assert chooser.seen[1]["waypoint"] is None  # plan used up once Hub is on the path
    assert check(r.to_dict(), g) == (True, "ok")


def test_no_plan_flag_skips_planning():
    chooser = PlanningChooser(["Hub", "Near"], ["Hub"])
    r = Agent(FakeGraph(WORLD), Ranker(), chooser, Config(plan=False)).run("Start", "Target")
    assert r.plan == [] and r.status == "reached" and chooser.calls == 2


def test_trace_and_live_events_match():
    seen = []
    chooser = ScriptedChooser(["Hub", "Near"])
    r = Agent(FakeGraph(WORLD), Ranker(), chooser, on_event=seen.append).run("Start", "Target")
    kinds = [e["kind"] for e in r.trace]
    assert seen == r.trace
    assert kinds[0] == "start" and kinds[-1] == "done"
    assert kinds.count("click") == 3 and r.trace[-1]["status"] == "reached"
    assert r.seconds >= 0


def test_backtrack_is_traced():
    g = FakeGraph({"Start": ["Dead", "Hub"], "Dead": ["Start"], "Hub": ["Target"],
                   "Target": []})
    r = Agent(g, Ranker(), ScriptedChooser(["Dead", "Hub"])).run("Start", "Target")
    assert r.status == "reached" and r.backtracks == 1
    assert any(e["kind"] == "backtrack" and e["page"] == "Dead" for e in r.trace)


def test_disambiguation_lists_main_meanings_first():
    links = ["Anna Kavan", "Bristol Mercury", "Mercury (element)", "Mercury Records",
             "Mercury (planet)", "Annual mercury"]
    top = likely_meanings("Mercury", links, n=3)
    assert set(top[:2]) == {"Mercury (element)", "Mercury (planet)"}
    assert top[2] == "Mercury Records"


def ok_reply(text='{"link": "A", "reason": "r"}'):
    return FakeResponse({"candidates": [{"content": {"parts": [{"text": text}]}}],
                         "modelVersion": "lite-1"})


def test_overloaded_model_falls_back_to_lite():
    session = FakeSession([FakeResponse(status=503), FakeResponse(status=503), ok_reply()])
    llm = Gemini(api_key="k", model="main", session=session, min_interval=0,
                 sleep=lambda s: None)
    llm.fallback_model = "lite"
    assert llm.choose_json("sys", "user") == {"link": "A", "reason": "r"}
    assert llm.model == "lite" and "switched to lite" in llm.switched


def test_ranker_pauses_embeddings_after_failure():
    from wikiagent.graph import ToolError

    class Broken:
        calls = 0

        def embed(self, texts):
            Broken.calls += 1
            raise ToolError("HTTP 429")

    ranker = Ranker(Broken())
    ranker.rank(["A", "B"], "T", "summary")
    ranker.rank(["A", "B"], "T", "summary")
    assert Broken.calls == 1 and "paused" in ranker.method


def test_link_to_target_beats_the_plan():
    g = FakeGraph({"Start": ["Hub", "Shortcut"], "Hub": ["Start"], "Shortcut": ["Target"],
                   "Target": []})
    chooser = PlanningChooser(["Shortcut"], ["Hub"])
    r = Agent(g, Ranker(), chooser).run("Start", "Target")
    ctx = chooser.seen[0]
    assert ctx["waypoint"] is None and ctx["candidates"][0]["title"] == "Shortcut"
    assert r.path == ["Start", "Shortcut", "Target"]
