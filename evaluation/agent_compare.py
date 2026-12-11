"""Compare the Claude repair agent with SIE-ranked context versus BM25 context, on every bundled case.

Usage: PROOFPATCH_CONTAINER=1 python -B evaluation/agent_compare.py [repeats]
Set PROOFPATCH_AGENT_TOPK=3 for the fixed-context test: the agent sees only the
ranker's top 3 regions, so ranking quality decides what it can fix.
Writes evaluation/agent-compare[-top<k>].json and prints a summary table.
"""
import json
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proofpatch.engine import ROOT  # noqa: E402
from proofpatch.runner import run  # noqa: E402

repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 1
cases = sorted(p.parent for p in (ROOT / "cases").glob("*/case.json"))
rows = []
# Interleave rankers so free-tier load swings hit both equally.
for case in cases:
    for i in range(repeats):
        for ranker in ("lexical", "sie"):
            r = run(case, ranker, "agent")
            a = r.get("agent") or {}
            rows.append({"case": case.name, "ranker": ranker, "repeat": i, "status": r["status"], "reason": r["reason"],
                         "attempts": r["attempts"], "turns": a.get("turns"), "tool_calls": a.get("tool_calls"),
                         "tokens": (a.get("input_tokens") or 0) + (a.get("output_tokens") or 0),
                         "seconds": r["elapsed_seconds"], "model": a.get("model"), "context": a.get("context"), "diff": r["diff"]})
            print(f'{ranker:8} {case.name:16} {r["status"]:13} trials={r["attempts"]} tokens={rows[-1]["tokens"]} {r["elapsed_seconds"]}s', flush=True)

summary = {}
for ranker in ("lexical", "sie"):
    sel = [x for x in rows if x["ranker"] == ranker]
    ok = [x for x in sel if x["status"] in ("verified", "needs_review")]
    summary[ranker] = {"runs": len(sel), "not_run": sum(x["status"] == "failed" and not x["tokens"] for x in sel), "reached_decision": len(ok),
                       "median_tokens": statistics.median(x["tokens"] for x in sel),
                       "median_seconds": statistics.median(x["seconds"] for x in sel),
                       "median_trials": statistics.median(x["attempts"] for x in sel)}
k = os.getenv("PROOFPATCH_AGENT_TOPK")
out = ROOT / "evaluation" / (f"agent-compare-top{k}.json" if k and k != "0" else "agent-compare.json")
out.write_text(json.dumps({"summary": summary, "runs": rows}, indent=2) + "\n")
print(json.dumps(summary, indent=2))
# Models used (should be one when LLM_MODEL pins a single model).
print("models:", sorted({x["model"] for x in rows if x["model"]}))
