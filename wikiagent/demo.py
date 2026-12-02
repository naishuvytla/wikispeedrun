"""Live browser demo.

/           Wikipedia view: the real article on the left, the agent in a sidebar.
            The agent highlights the links it weighs, scrolls to its pick, and
            clicks through, page by page.
/dashboard  Race view: LLM agent and baseline side by side.

Standard library plus requests. Each run streams its trace events to the page
with Server-Sent Events, so everything appears as it happens.

    python -m wikiagent demo            # then open http://localhost:8000
"""
import json
import os
import re
import threading
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import golden
from .agent import Agent, Config, GreedyBaseline, LLMChooser
from .cache import PageCache
from .checker import check
from .graph import ToolError
from .ranking import Ranker
from .wikipedia import WikipediaGraph

import requests

PAGE = Path(__file__).with_name("demo.html")       # race dashboard
VIEWER = Path(__file__).with_name("viewer.html")   # Wikipedia view
API = "https://en.wikipedia.org/w/api.php"


class ArticleFetcher:
    """Rendered article HTML for the viewer, kept in a small in-memory LRU."""

    def __init__(self, size=200):
        self.items, self.size, self.lock = OrderedDict(), size, threading.Lock()
        self.session = requests.Session()
        contact = os.environ.get("WIKI_CONTACT", "")
        self.session.headers["User-Agent"] = (
            "CIS1990-WikiSpeedrun/0.1" + (f" ({contact})" if contact else ""))

    def get(self, title):
        with self.lock:
            if title in self.items:
                self.items.move_to_end(title)
                return self.items[title]
        r = self.session.get(API, timeout=20, params={
            "action": "parse", "page": title, "prop": "text|displaytitle",
            "redirects": 1, "format": "json", "formatversion": 2,
            "disableeditsection": 1, "disabletoc": 1})
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise ToolError(data["error"].get("info", "page not found"))
        page = {"title": data["parse"]["title"], "html": clean(data["parse"]["text"])}
        with self.lock:
            self.items[title] = page
            if len(self.items) > self.size:
                self.items.popitem(last=False)
        return page


def clean(html):
    """Make Wikipedia's article HTML safe and self-contained for the viewer."""
    html = re.sub(r"<script\b.*?</script>", "", html, flags=re.S | re.I)
    html = re.sub(r"\son\w+=\"[^\"]*\"", "", html)  # inline event handlers
    html = re.sub(r'(src|srcset)="//', r'\1="https://', html)
    html = html.replace(", //upload.", ", https://upload.")  # later srcset entries
    return html


FETCHER = ArticleFetcher()


def build_agent(kind, cache_path, plan, limit, on_event):
    cache = PageCache(cache_path)
    graph = WikipediaGraph(cache, max_requests_per_run=150)
    llm = None
    if kind == "llm":
        from .llm import Gemini
        llm = Gemini()
        chooser = LLMChooser(llm, golden.format_samples(golden.load()))
    else:
        chooser = GreedyBaseline()
    ranker = Ranker(llm, cache)
    agent = Agent(graph, ranker, chooser, Config(click_limit=limit, plan=plan),
                  on_event=on_event)
    return agent, graph, llm


class Handler(BaseHTTPRequestHandler):
    cache_path = "data/cache.sqlite"

    def log_message(self, *args):  # keep the terminal quiet
        pass

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self.send_body(VIEWER.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/dashboard":
            self.send_body(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/page":
            title = parse_qs(url.query).get("title", [""])[0].strip()
            try:
                body, code = json.dumps(FETCHER.get(title)).encode(), 200
            except (ToolError, requests.RequestException, KeyError, ValueError) as e:
                body, code = json.dumps({"error": str(e)}).encode(), 502
            self.send_body(body, "application/json", code)
        elif url.path == "/api/run":
            self.stream_run(parse_qs(url.query))
        else:
            self.send_error(404)

    def send_body(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_event(self, data):
        self.wfile.write(f"data: {json.dumps(data)}\n\n".encode())
        self.wfile.flush()

    def stream_run(self, q):
        get = lambda k, d="": q.get(k, [d])[0].strip()  # noqa: E731
        start, target = get("start"), get("target")
        kind = "baseline" if get("agent") == "baseline" else "llm"
        plan = get("plan", "1") == "1"
        limit = max(1, min(int(get("limit", "12") or 12), 25))

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            agent, graph, llm = build_agent(kind, self.cache_path, plan, limit,
                                            self.send_event)
            result = agent.run(start, target).to_dict()
            if llm:
                result["model_id"] = llm.model_version
                if llm.switched:
                    result["events"].append(llm.switched)
            verified, why = check(result, graph, limit) if result["status"] == "reached" \
                else (False, result["status"])
            self.send_event({"kind": "result", "verified": verified, "why": why,
                             "model_id": result["model_id"], "seconds": result["seconds"],
                             "hops": result["hops"], "events": result["events"]})
        except (BrokenPipeError, ConnectionResetError):
            return  # the browser closed the tab
        except (ToolError, SystemExit, Exception) as e:  # show any failure on the page
            try:
                self.send_event({"kind": "error", "message": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass


def serve(port=8000, cache_path="data/cache.sqlite", open_browser=True):
    Handler.cache_path = cache_path
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}"
    print(f"Wikipedia Speedrun demo running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
