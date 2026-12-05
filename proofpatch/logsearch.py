"""Read-only function search over the pinned public Click corpus."""
from __future__ import annotations

import hashlib
import json
import re
import time
from functools import lru_cache

from .engine import ROOT, source_units
from .intake import intake
from .retrieval import SIEError, rank


@lru_cache(maxsize=1)
def corpus():
    candidates, symbols, seen = {}, {}, set()
    raw = 0
    revisions = []
    for case in sorted((ROOT / "cases").glob("*/case.json")):
        revision = json.loads(case.read_text())["base_sha"]
        if revision in revisions:
            continue
        revisions.append(revision)
        units, _ = source_units(case.parent)
        raw += len(units)
        for symbol, source in units.items():
            digest = hashlib.sha256(source.encode()).digest()
            if (symbol, digest) in seen:
                continue
            seen.add((symbol, digest))
            key = revision[:12] + ":" + symbol
            candidates[key] = source
            symbols[key] = symbol
    return candidates, symbols, raw, revisions


def search_log(log: str, *, mode: str = "lexical", top_k: int = 3, min_confidence: float = .75) -> dict:
    """Return public symbol locations with scores. Preserves the pasted log only in memory."""
    if mode not in {"lexical", "sie"} or type(top_k) is not int or not 1 <= top_k <= 12:
        raise ValueError("Choose lexical or sie and a top_k between 1 and 12.")
    start = time.perf_counter()
    parsed = intake(log, mode="local", min_confidence=min_confidence)
    candidates, symbols, _, revisions = corpus()
    result = {"status": parsed["status"], "reason": parsed["reason"], "mode": mode,
              "confidence": parsed["confidence"], "corpus_size": len(candidates),
              "evidence_fields": sorted({c["field"] for c in parsed["citations"]}), "hits": []}
    if parsed["status"] == "ready":
        # This index covers Click only. A Click path, library mention or public qualified
        # symbol connects a traceback to the project before a generic test is ranked.
        scope = re.search(r"\bclick\b", log, flags=re.IGNORECASE)
        frames = " ".join(f["function"] for f in parsed["frames"] if re.search(r"(?:^|[/\\])click[/\\]", f["file"]))
        if not scope and not frames:
            result.update(status="ask", reason="Include the Click library frame or identify the affected Click API.")
        else:
            # Drop filesystem paths and potential secrets from the remote query. Keep only
            # tokens already present in the public corpus, and exclude long opaque tokens.
            vocabulary = _public_vocabulary()
            fields = " ".join([parsed["test"] or "", parsed["exception"] or "", parsed["message"] or "", frames])
            query = " ".join(t for t in re.findall(r"[A-Za-z]{2,40}", fields.lower()) if t in vocabulary)
            if not query:
                result.update(status="ask", reason="Include the affected Click API and failing assertion.")
            else:
                try:
                    ranked = rank(query, candidates, mode)
                    seen = set()
                    for i, hit in enumerate(ranked, 1):
                        key = hit["id"]
                        symbol = symbols[key]
                        if symbol in seen:
                            continue
                        seen.add(symbol)
                        prefix, _ = key.split(":", 1)
                        revision = next(rev for rev in revisions if rev.startswith(prefix))
                        rel = symbol.split("::", 1)[0]
                        result["hits"].append({"symbol": symbol, "file": rel, "revision": revision,
                                               "score": hit["score"], "rank": i})
                        if len(result["hits"]) == top_k:
                            break
                    result["reason"] = "Candidate functions from the indexed Click revisions."
                except SIEError:
                    result.update(status="abstain", reason="SIE could not score the candidates. Check the configured endpoint.")
    result["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return result


@lru_cache(maxsize=1)
def _public_vocabulary():
    candidates, _, _, _ = corpus()
    return {word for key, source in candidates.items()
            for word in re.findall(r"[a-z]{2,40}", (key + " " + source).lower())}
