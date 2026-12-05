"""Measure code localization on manually labeled, grouped diagnostic vignettes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proofpatch.logsearch import corpus
from proofpatch.retrieval import DEFAULT_RERANK_MODEL, rank


def summarize(results, mode):
    ranks = [record[mode]["rank"] for record in results]
    return {
        "n": len(ranks),
        "hit_at_1": sum(v == 1 for v in ranks) / len(ranks),
        "hit_at_3": sum(v is not None and v <= 3 for v in ranks) / len(ranks),
        "mrr_at_12": sum((1 / v) if v else 0 for v in ranks) / len(ranks),
        "median_ms": round(statistics.median(row[mode]["elapsed_ms"] for row in results), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "eval/metrics.json")
    args = parser.parse_args()
    labels_file = ROOT / "eval/labels.json"
    labels = json.loads(labels_file.read_text())
    index_start = time.perf_counter()
    candidates, symbols, raw, revisions = corpus()
    index_ms = round(1000 * (time.perf_counter() - index_start), 3)
    results = []
    for i, (split, group, name, query) in enumerate(labels):
        gold = "src/click/" + name
        if gold not in symbols.values():
            raise ValueError(f"Gold symbol missing from snapshots: {gold}")
        row = {"id": f"Q{i + 1:02}", "split": split, "group": group, "query": query, "gold": gold}
        for mode in ("lexical", "sie"):
            start = time.perf_counter()
            timing = {}
            ranked = rank(query, candidates, mode, timing=timing)
            elapsed = 1000 * (time.perf_counter() - start)
            pos = next((n for n, r in enumerate(ranked, 1) if symbols[r["id"]] == gold), None)
            row[mode] = {"rank": pos, "elapsed_ms": round(elapsed, 2), "timing": timing, "top_ids": [r["id"] for r in ranked]}
        results.append(row)
    groups = {split: {r["group"] for r in results if r["split"] == split} for split in ("test", "dev")}
    assert not groups["test"] & groups["dev"]
    dataset = {"cases": len(labels), "groups": sum(len(g) for g in groups.values()), "distinct_units": len(candidates),
               "raw_units": raw, "distinct_symbols": len(set(symbols.values())), "revisions": revisions,
               "split_counts": dict(Counter(r["split"] for r in results)),
               "labels_sha256": hashlib.sha256(labels_file.read_bytes()).hexdigest()}
    metrics = {"dataset": dataset, "model": os.getenv("SIE_RERANK_MODEL") or DEFAULT_RERANK_MODEL,
               "splits": {s: {mode: summarize([r for r in results if r["split"] == s], mode)
                              for mode in ("lexical", "sie")} for s in groups},
               "limitations": ["Authored diagnostic vignettes, not observed failures or verified repairs.",
                               "Case authors knew the Click APIs. Groups use disjoint functionality but one project.",
                               "Multiple source versions can retrieve the same symbol. Exact symbol and identical source pairs are deduplicated.",
                               "A hit is any revision of the labeled symbol. MRR uses the top 12 results."],
               "operations": {"corpus_build_ms": index_ms, "rerank_requests": len(results),
                              "median_shortlist_ms": round(statistics.median(r["sie"]["timing"]["bm25_ms"] for r in results), 2),
                              "median_rerank_http_ms": round(statistics.median(r["sie"]["timing"]["rerank_http_ms"] for r in results), 2),
                              "inference_cost_usd": None, "cost_note": "No billing data collected; local CPU run."},
               "results": results}
    tmp = args.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(metrics, indent=2) + "\n")
    tmp.replace(args.out)
    print(json.dumps({"dataset": dataset, "splits": metrics["splits"]}, indent=2))


if __name__ == "__main__":
    main()
