"""Sample the held-out test set: random Wikipedia start and target articles.

Run once, before any test run, then never edit cases/test.jsonl. The sampler
keeps pairs that are fair to attempt within 12 clicks:
  - start: a real article (not a list or disambiguation page) with >= 30 links
  - target: a real article that >= 100 other articles link to
Everything else about the pair is random, so difficulty is not hand-picked.

    python eval/make_test_cases.py 25
"""
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import requests

API = "https://en.wikipedia.org/w/api.php"
S = requests.Session()
S.headers["User-Agent"] = "CIS1990-WikiSpeedrun/0.1 (" + os.environ.get("WIKI_CONTACT", "student") + ")"


def get(**params):
    time.sleep(0.3)  # be polite to the API
    r = S.get(API, params={"format": "json", "formatversion": 2, **params}, timeout=20)
    r.raise_for_status()
    return r.json()


def random_titles(n):
    data = get(action="query", list="random", rnnamespace=0, rnlimit=n)
    return [p["title"] for p in data["query"]["random"]]


def usable(title):
    low = title.lower()
    if low.startswith(("list of", "lists of", "index of", "outline of")) or "(disambiguation)" in low:
        return False
    data = get(action="query", titles=title, prop="pageprops", ppprop="disambiguation")
    page = data["query"]["pages"][0]
    return "missing" not in page and "disambiguation" not in page.get("pageprops", {})


def link_count(title, cap=30):
    data = get(action="query", titles=title, prop="links", plnamespace=0, pllimit=cap)
    return len(data["query"]["pages"][0].get("links", []))


def backlink_count(title, cap=100):
    data = get(action="query", list="backlinks", bltitle=title, blnamespace=0,
               bllimit=cap, blfilterredir="nonredirects")
    return len(data["query"]["backlinks"])


def main(n=25, out="cases/test.jsonl"):
    if Path(out).exists():
        sys.exit(f"{out} already exists. The test set is frozen; do not resample it.")
    starts, targets = [], []
    while len(starts) < n:
        for t in random_titles(20):
            if len(starts) < n and usable(t) and link_count(t) >= 30:
                starts.append(t)
    while len(targets) < n:
        for t in random_titles(20):
            if len(targets) < n and t not in starts and usable(t) and backlink_count(t) >= 100:
                targets.append(t)
    cases = [{"id": f"test-{i + 1:02d}", "start": s, "target": t,
              "source": f"random sample by eval/make_test_cases.py on {date.today()}"}
             for i, (s, t) in enumerate(zip(starts, targets))]
    Path(out).write_text("".join(json.dumps(c) + "\n" for c in cases))
    print(f"Wrote {len(cases)} cases to {out}")
    for c in cases:
        print(f"  {c['id']}: {c['start']} -> {c['target']}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 25)
