"""Thin Gemini REST client: JSON chat, embeddings, retries, usage logging."""
import json
import os
import time

import requests

from .graph import ToolError

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
RETRYABLE = {429, 500, 502, 503, 504}
_overloaded = {}  # model -> time it failed, so later runs in this process skip it for a while


class Gemini:
    def __init__(self, api_key=None, model=None, embed_model=None, session=None,
                 min_interval=None, retries=4, backoff=2.0, sleep=time.sleep):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise SystemExit("Set GEMINI_API_KEY first, or use --agent baseline.")
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
        # Used when the main model is overloaded (503) or out of quota (429).
        self.fallback_model = os.environ.get("GEMINI_FALLBACK_MODEL",
                                             "gemini-flash-lite-latest")
        self.switched = None  # note for the run log when the fallback kicks in
        failed_at = _overloaded.get(self.model)
        if failed_at and time.monotonic() - failed_at < 600 and self.fallback_model:
            self.switched = f"{self.model} was unavailable earlier, using {self.fallback_model}"
            self.model = self.fallback_model
        self.embed_model = embed_model or os.environ.get(
            "GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.session = session or requests.Session()
        # Pacing for free-tier per-minute limits. Lower it if your quota allows.
        self.min_interval = float(os.environ.get("GEMINI_MIN_INTERVAL", 4.0)) \
            if min_interval is None else min_interval
        self.retries, self.backoff, self.sleep = retries, backoff, sleep
        self.calls = 0
        self.embed_calls = 0
        self.input_tokens = self.output_tokens = 0
        self.call_log = []  # F7: one entry per model call (kind, model, seconds, tokens)
        self.model_version = None
        self._last = {}  # per model: chat and embeddings have separate quotas

    def _post(self, url, body, retries=None):
        retries = self.retries if retries is None else retries
        last_error = "unknown"
        for attempt in range(retries + 1):
            key = url.rsplit("/", 1)[-1].split(":")[0]
            wait = self.min_interval - (time.monotonic() - self._last.get(key, 0.0))
            if wait > 0:
                self.sleep(wait)
            self._last[key] = time.monotonic()
            try:
                r = self.session.post(url, json=body, timeout=30,
                                      headers={"x-goog-api-key": self.api_key})
                if r.status_code not in RETRYABLE:
                    if r.status_code >= 400:
                        raise ToolError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
                    return r.json()
                last_error = f"HTTP {r.status_code}"
            except (requests.Timeout, requests.ConnectionError) as e:
                last_error = type(e).__name__
            if attempt < retries:
                self.sleep(self.backoff * 2**attempt)
        raise ToolError(f"Gemini gave up after retries: {last_error}")

    def choose_json(self, system, user):
        self.calls += 1
        t0 = time.monotonic()
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0,
                                 "responseMimeType": "application/json"},
        }
        can_fall_back = self.fallback_model and self.fallback_model != self.model
        try:
            # Fewer retries when a fallback exists, so an overloaded model costs seconds.
            data = self._post(f"{BASE}/{self.model}:generateContent", body,
                              retries=1 if can_fall_back else None)
        except ToolError as e:
            if not can_fall_back or "gave up" not in str(e):
                raise
            self.switched = f"{self.model} unavailable ({e}), switched to {self.fallback_model}"
            _overloaded[self.model] = time.monotonic()
            self.model = self.fallback_model
            data = self._post(f"{BASE}/{self.model}:generateContent", body)
        self.model_version = data.get("modelVersion", self.model)
        usage = data.get("usageMetadata", {})
        self.input_tokens += usage.get("promptTokenCount", 0)
        self.output_tokens += usage.get("candidatesTokenCount", 0)
        self.call_log.append({"kind": "chat", "model": self.model_version,
                              "seconds": round(time.monotonic() - t0, 3),
                              "input_tokens": usage.get("promptTokenCount", 0),
                              "output_tokens": usage.get("candidatesTokenCount", 0),
                              "prompt_chars": len(system) + len(user)})
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except (KeyError, IndexError, ValueError) as e:
            raise ToolError(f"bad model output: {e}") from e

    def embed(self, texts):
        """Embeddings only help ranking, so fail fast instead of retrying for long."""
        vectors = []
        for i in range(0, len(texts), 100):  # API batch limit
            self.embed_calls += 1
            data = self._post(f"{BASE}/{self.embed_model}:batchEmbedContents", retries=1, body={
                "requests": [{
                    "model": f"models/{self.embed_model}",
                    "content": {"parts": [{"text": t}]},
                    "outputDimensionality": 256,  # small vectors keep the cache small
                } for t in texts[i:i + 100]]
            })
            vectors += [e["values"] for e in data["embeddings"]]
        return vectors
