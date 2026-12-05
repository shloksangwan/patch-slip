"""Rank candidate Python snippets by BM25 or Superlinked Inference Engine."""

from __future__ import annotations

import json
import math
import os
import re
import time
from contextvars import ContextVar

HTTP_TRACE = ContextVar("sie_http_trace", default=None)
HTTP_TIMEOUT = ContextVar("sie_http_timeout", default=120.0)
from collections import Counter
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


DEFAULT_BASE = "https://api.superlinked.com"
SHORTLIST_SIZE = 12
DEFAULT_RERANK_MODEL = "Qwen/Qwen3-Reranker-0.6B"


class SIEError(RuntimeError):
    """The inference service could not return a usable result."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward authorization or source to a different origin.


def post_json(route: str, payload: dict, *, base: str | None = None) -> dict:
    origin = (base or os.getenv("SIE_BASE_URL") or DEFAULT_BASE).rstrip("/")
    parts = urlsplit(origin)
    loopback = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if (parts.scheme != "https" and not (loopback and parts.scheme == "http")) or (
        parts.username or parts.password or parts.query or parts.fragment or not parts.hostname
    ):
        raise SIEError("Use an HTTPS SIE origin, or HTTP on localhost.")
    if parts.path not in {"", "/v1"}:
        raise SIEError("SIE_BASE_URL must be an origin, optionally ending in /v1.")
    origin = f"{parts.scheme}://{parts.netloc}"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    # Never forward the cloud API key to a local/custom service by accident.
    key = os.getenv("SIE_API_KEY") if origin == DEFAULT_BASE else os.getenv("SIE_LOCAL_API_KEY")
    if origin == DEFAULT_BASE and not key:
        raise SIEError("Set SIE_API_KEY for SIE Serverless, or SIE_BASE_URL for your SIE server.")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = Request(origin + route, data=json.dumps(payload).encode(), headers=headers)
    opener = build_opener(NoRedirect())
    trace = HTTP_TRACE.get()
    started = time.perf_counter()
    def report(result):
        if trace is not None:
            trace({"model":payload.get("model",route.removeprefix("/v1/score/")),"input":payload,"output":result,"seconds":round(time.perf_counter()-started,4)})
    for attempt in range(3):
        try:
            with opener.open(request, timeout=HTTP_TIMEOUT.get()) as response:
                data = json.load(response)
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            report(data)
            return data
        except HTTPError as error:
            retry = error.headers.get("Retry-After", "")
            if HTTP_TIMEOUT.get() >= 120 and attempt < 2 and error.code in (429, 503) and retry.isdigit() and int(retry) <= 60:
                time.sleep(int(retry))
                continue
            report({"error":f"HTTP {error.code}"})
            raise SIEError(f"SIE returned HTTP {error.code}. Check model availability and service status.") from None
        except (OSError, URLError, ValueError) as error:
            report({"error":type(error).__name__})
            raise SIEError(f"Unable to read the SIE response ({type(error).__name__}).") from None
    raise SIEError("SIE capacity was unavailable.")


def _tokens(text: str) -> list[str]:
    split_case = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z]+|[0-9]+", split_case.lower())


def _lexical(query: str, candidates: dict[str, str]) -> list[dict]:
    counts = {name: Counter(_tokens(name + "\n" + source)) for name, source in candidates.items()}
    frequencies = Counter(token for terms in counts.values() for token in terms)
    sizes = {name: sum(terms.values()) for name, terms in counts.items()}
    average = max(1.0, sum(sizes.values()) / len(counts))
    words = set(_tokens(query))
    results = []
    for name, terms in counts.items():
        score = 0.0
        for word in sorted(words & terms.keys()):
            weight = math.log1p((len(counts) - frequencies[word] + 0.5) / (frequencies[word] + 0.5))
            normalizer = 1.2 * (0.25 + 0.75 * sizes[name] / average)
            score += weight * (2.2 * terms[word]) / (terms[word] + normalizer)
        results.append({"id": name, "score": score})
    return sorted(results, key=lambda row: (-row["score"], row["id"]))


def rank(query: str, candidates: dict[str, str], mode: str = "lexical", observer=None, *, timing: dict | None = None) -> list[dict]:
    """Rank the supplied candidates. An unavailable SIE call raises SIEError."""
    if mode not in {"lexical", "sie"}:
        raise ValueError("mode must be 'lexical' or 'sie'")
    if not candidates:
        return []
    started = time.perf_counter()
    shortlist = _lexical(query, candidates)[:SHORTLIST_SIZE]
    if timing is not None:
        timing["bm25_ms"] = round(1000 * (time.perf_counter() - started), 3)
        timing["rerank_http_ms"] = None
    if mode == "lexical":
        return shortlist
    model = os.getenv("SIE_RERANK_MODEL") or DEFAULT_RERANK_MODEL
    batch = [hit["id"] for hit in shortlist]
    results = []
    payload = {
        "query": {"text": query[-4000:]},
        "items": [{"id": name, "text": (name + "\n" + candidates[name])[:6000]} for name in batch],
    }
    started = time.perf_counter()
    request_start = time.perf_counter()
    data = post_json("/v1/score/" + quote(model, safe="/"), payload)
    if observer is not None:
        observer(model, payload, data, round(time.perf_counter()-started, 4))
    if timing is not None:
        timing["rerank_http_ms"] = round(1000 * (time.perf_counter() - request_start), 3)
    returned = set()
    try:
        for hit in data["scores"]:
            name = hit["item_id"]
            score = hit["score"]
            if name not in batch or name in returned or type(score) not in {int, float} or not math.isfinite(score):
                raise ValueError
            returned.add(name)
            results.append({"id": name, "score": float(score)})
        if returned != set(batch):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise SIEError("SIE returned missing, invalid, or duplicate candidate scores.") from None
    return sorted(results, key=lambda row: (-row["score"], row["id"]))
