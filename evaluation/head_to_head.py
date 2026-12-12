"""Patch Slip (test-first mode) against a self-graded agent, on the same issues and model.

Usage: python evaluation/head_to_head.py <click-clone> [--cases evaluation/harvest] [--ranker sie]
       python evaluation/head_to_head.py --summary

Every case starts from a green existing suite and a real issue. Both systems are scored
on the final source with the maintainers' hidden regression tests, which neither saw:
  correct  the system shipped a fix and the hidden tests pass (existing suite still green)
  wrong    the system shipped a fix and the hidden tests fail, or it broke the suite
  held     the system shipped nothing
Intent: Patch Slip's frozen test is also run against the maintainers' own fix. If it passes
there, the agent's test asked for the same behavior the maintainers chose.

Results are written one file per case and system, so a run stopped by free-tier quota
resumes where it left off. Each result records the commit it ran on. head-to-head-v1/ holds
the first 12 cases measured before the v2 agent changes.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proofpatch import baseline, engine  # noqa: E402
from proofpatch.agent import AgentError  # noqa: E402
from proofpatch.runner import run  # noqa: E402

OUT = ROOT / "evaluation" / "head-to-head"
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def intent_match(case, meta, code, repo):
    """Does the agent's test pass once the maintainers' own fix is applied?"""
    if not repo or not meta.get("fix_sha"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "t"
        shutil.copytree(case / "src", tree / "src")
        shutil.copytree(case / "compatibility", tree / "tests")
        if (case / "pytest.ini").is_file():
            shutil.copyfile(case / "pytest.ini", tree / "pytest.ini")
        for rel in meta["expected_files"]:
            fixed = subprocess.check_output(["git", "-C", str(repo), "show", f'{meta["fix_sha"]}:{rel}'])
            (tree / rel).write_bytes(fixed)
        (tree / engine.REPRO).write_text(code)
        return engine.execute_tests(tree, "docker", "existing")["passed"]


def score_patchslip(record, case, meta, repo):
    held = record.get("heldout")
    shipped = record["status"] == "verified"
    verdict = "held" if not shipped else "correct" if held and held["passed"] else "wrong"
    code = (record.get("repro_test") or {}).get("code")
    return {"verdict": verdict, "wrote_test": bool(code),
            "intent_match": intent_match(case, meta, code, repo) if code else None,
            "status": record["status"], "reason": record.get("reason", "")[:300]}


def score_baseline(record):
    ok = record["existing"]["passed"] and record["heldout"]["passed"]
    verdict = "held" if not record["claimed"] else "correct" if ok else "wrong"
    return {"verdict": verdict, "wrote_test": record["wrote_test"], "claimed": record["claimed"],
            "existing_green": record["existing"]["passed"], "heldout_passed": record["heldout"]["passed"]}


def evaluate(cases, repo, ranker):
    OUT.mkdir(parents=True, exist_ok=True)
    for case in cases:
        meta = json.loads((case / "case.json").read_text())
        for system in ("patchslip", "baseline"):
            path = OUT / f'{meta["id"]}__{system}.json'
            if path.exists():
                continue
            print(f'{meta["id"]} · {system} ...', flush=True)
            try:
                if system == "patchslip":
                    record = run(case, ranker, "agent", "docker", reproduce=True)
                    if record["status"] == "failed" and "No model answered" in record["reason"]:
                        raise AgentError(record["reason"])
                    scored = score_patchslip(record, case, meta, repo)
                    usage = [record.get("test_writer") or {}, record.get("agent") or {}]
                else:
                    record = baseline.solve(case, ranker)
                    scored = score_baseline(record)
                    usage = [record]
            except AgentError as err:
                print(f"Stopping: model quota or outage ({err}). Rerun later to resume.")
                return False
            scored.update(id=meta["id"], system=system, issue_url=meta.get("issue_url", ""), commit=COMMIT,
                          model=",".join(sorted({u.get("model") or "" for u in usage} - {""})),
                          calls=sum(u.get("turns", 0) for u in usage))
            path.write_text(json.dumps({"score": scored, "record": record}, indent=1, default=str) + "\n")
            print(f'  {scored["verdict"]}', flush=True)
    return True


def summary():
    rows = [json.loads(p.read_text())["score"] for p in sorted(OUT.glob("*.json")) if "__" in p.name]
    paired = {}
    for r in rows:
        paired.setdefault(r["id"], {})[r["system"]] = r
    both = {k: v for k, v in paired.items() if len(v) == 2}
    table = {}
    for system in ("patchslip", "baseline"):
        got = [v[system] for v in both.values()]
        table[system] = {v: sum(r["verdict"] == v for r in got) for v in ("correct", "wrong", "held")}
        table[system]["cases"] = len(got)
        table[system]["wrote_test"] = sum(bool(r["wrote_test"]) for r in got)
    intents = [v["patchslip"]["intent_match"] for v in both.values() if v["patchslip"]["intent_match"] is not None]
    table["patchslip"]["intent_checked"] = len(intents)
    table["patchslip"]["intent_match"] = sum(intents)
    runs = [r for v in both.values() for r in v.values()]
    meta = {"commits": sorted({r.get("commit", "") for r in runs} - {""}),
            "models": sorted({m for r in runs for m in (r.get("model") or "").split(",") if m})}
    (OUT / "summary.json").write_text(json.dumps({"table": table, **meta, "cases": both}, indent=1) + "\n")
    print(json.dumps(table, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path, nargs="?")
    parser.add_argument("--cases", type=Path, default=ROOT / "evaluation" / "harvest")
    parser.add_argument("--ranker", default="sie" if os.getenv("SIE_API_KEY") else "lexical")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if not args.summary:
        cases = sorted(p for p in args.cases.iterdir() if (p / "case.json").is_file())
        evaluate(cases, args.repo, args.ranker)
    summary()


if __name__ == "__main__":
    main()
