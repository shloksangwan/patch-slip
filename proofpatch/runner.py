from __future__ import annotations

import json
import itertools
import os
import hashlib
import platform
import shutil
import tempfile
import time
from pathlib import Path

from . import engine
from .retrieval import rank, DEFAULT_RERANK_MODEL
from .history import expressions
from .model import Abstained


def run(case: Path, ranker="lexical", strategy="history", backend="local", budget=24, history_root=None, observer=None,
        reproduce=False):
    """reproduce=True: the existing suite is green; the agent must first write a failing test from the issue."""
    metadata = json.loads((case / "case.json").read_text())
    start = time.perf_counter()
    result = {key:metadata.get(key, "") for key in ("id","title","summary","issue_url","base_sha","fix_sha","previous_sha")}
    if metadata.get("planted"):
        result["planted"] = metadata["planted"]  # shown to reviewers only; never passed to the agent
    result.update(controller_python=platform.python_version(), mode=strategy, reproduce=reproduce, retrieval_mode=ranker, backend=backend, status="failed", reason="", diff="",
                  checks=[], ranking=[], events=[], source_rank=None, attempts=0)
    def event(step, detail, **data):
        if observer is not None:
            observer(step, detail, data)
        result["events"].append({"step":step, "detail":detail})
    try:
        with tempfile.TemporaryDirectory(prefix="proofpatch-") as tmp:
            tree = Path(tmp) / "checkout"
            event("Ingest", "Preparing a disposable copy of the pinned source and tests.", revision=result["base_sha"], previous=result["previous_sha"])
            engine.copy_case(case, tree)
            result["blocked_action"] = engine.policy_probe(tree)
            event("Policy check", result["blocked_action"]["reason"], policy=result["blocked_action"])
            test_digest = engine.digest(tree)
            result["test_sha256"] = test_digest
            if strategy in ("model","agent") and backend != "docker" and os.getenv("PROOFPATCH_CONTAINER") != "1":
                raise engine.Refused("Generated Python must run in the isolated Docker backend.")
            if reproduce:
                before = reproduce_issue(tree, case, metadata, ranker, backend, result, event)
                test_digest = result["test_sha256"] = engine.digest(tree)
            else:
                before = engine.execute_tests(tree, backend, "before")
            result["checks"].append(before)
            event("Baseline test", "Ran the frozen regression tests on the broken revision.", check=before)
            if before["returncode"] != 1 or before["tests"] < 1 or not any(m in before["output"] for m in ("FAIL:", "ERROR:", "FAILED ")):
                raise ValueError("The baseline did not reproduce a test failure. Inspect its output.")
            event("Reproduced",f'{before["tests"]} tests ran against the failing revision.')
            compatibility = (tree / "compatibility").is_dir()
            if compatibility:
                contract = engine.execute_tests(tree,backend,"compat_before")
                result["checks"].append(contract)
                event("Compatibility baseline", "Checked existing behavior before any edit.", check=contract)
                if not contract["passed"]:
                    raise ValueError("The pre-existing compatibility check failed before repair.")
            candidates, spans = engine.source_units(tree)
            # Ignore green test names: they add irrelevant terms, especially in broad suites.
            query = before["output"].split("=" * 70,1)[-1][-3500:]
            retrieval_start = time.perf_counter()
            event("Source search", f"Indexed {len(candidates)} functions and source regions.", query=query, candidate_count=len(candidates), method=ranker)
            def observe_score(model, payload, scores, seconds):
                event("SIE score", "The reranker scored the shortlisted source snippets.", model=model,input=payload,output=scores,seconds=seconds)
            ranking = rank(query, candidates, mode=ranker, observer=observe_score if observer else None)
            result.update(retrieval_seconds=round(time.perf_counter()-retrieval_start,4), candidate_count=len(candidates), model=os.getenv("SIE_RERANK_MODEL") or DEFAULT_RERANK_MODEL if ranker=="sie" else "BM25")
            result["ranking"] = ranking
            event("Ranked functions",f"{ranker} ranked {len(ranking)} source regions.", ranking=ranking, model=result["model"], seconds=result["retrieval_seconds"])
            state = {"compat": contract if compatibility else None}

            def trial(rel, new, label):
                """Apply one candidate, run frozen tests, keep it only if they pass."""
                target = engine.edit_target(tree,rel)
                old = target.read_text()
                result["attempts"] += 1
                event("Proposed patch",label, diff=engine.delta(rel,old,new), attempt=result["attempts"])
                target.write_text(new)
                after = engine.execute_tests(tree,backend,"after")
                after["attempt"] = result["attempts"]
                result["checks"].append(after)
                event("Trial " + str(result["attempts"]), label, check=after)
                if engine.digest(tree) != test_digest:
                    raise engine.Refused("Test contents changed during verification.")
                if after["passed"] and before["tests"] == after["tests"]:
                    result.update(status="verified", reason=label, diff=engine.delta(rel,old,new), repaired_file=rel)
                    event("Regression suite passed",f'{after["tests"]} tests passed with the original test checksum.')
                    if compatibility:
                        contract_after = engine.execute_tests(tree,backend,"compat_after")
                        result["checks"].append(contract_after)
                        event("Compatibility check", "Tested the patch against the original behavior.", check=contract_after)
                        if not contract_after["passed"] or contract_after["tests"] != state["compat"]["tests"]:
                            if not contract_after["tests"]:
                                raise ValueError("Compatibility verification did not run successfully.")
                            result.update(status="needs_review", reason="Requested behavior conflicts with a previously passing upstream test.")
                            event("Human decision required",result["reason"])
                    if engine.digest(tree) != test_digest:
                        raise engine.Refused("Verification changed the frozen test suite.")
                    return after, True
                target.write_text(old)
                if after["returncode"] not in (0,1) or not after["tests"]:
                    raise ValueError("Verification infrastructure failed. Inspect the last check.")
                return after, False

            history = history_root or engine.ROOT / "evaluation" / "history" / case.name
            if strategy == "history":
                if not history.is_dir():
                    raise ValueError("An earlier source snapshot is required for history search.")
                proposals = itertools.chain(expressions(tree,history,ranking),
                                            engine.reverse_candidates(tree,history,ranking,spans))
                for rel, new, label in proposals:
                    if result["attempts"] >= budget:
                        break
                    if trial(rel, new, label)[1]:
                        break
            elif strategy == "agent":
                from .agent import repair
                issue = f'{metadata.get("title","")}\n{metadata.get("summary","")}'
                if result.get("repro_test"):
                    t = result["repro_test"]
                    issue += ("\n\nThe frozen test written from this issue (it must pass; you cannot edit it):\n" + t["code"]
                              + ("\nThe test writer read these regions: " + "; ".join(t["read"]) if t.get("read") else ""))
                outcome = repair(tree, query, issue, candidates, spans, ranker, trial, event,
                                 history if history.is_dir() else None, budget=min(budget, 6))
                result["agent"] = outcome["usage"]
                if outcome["status"] != "patched":
                    result["reason"] = outcome["reason"]
            else:
                from .model import propose
                selected = {item["id"]:candidates[item["id"]] for item in ranking[:8]}
                edit = propose(query, selected)
                edit["path"] = spans[edit["path"]][0]
                rel, new, label = engine.make_edit(tree,edit,{spans[k][0] for k in selected})
                trial(rel, new, label)
            if result["status"] not in {"verified","needs_review"}:
                result.update(status="abstained",reason=result["reason"] or f'No verified patch within {result["attempts"]} trials.')
            if reproduce and result["status"] == "verified" and (case / "tests").is_dir():
                # Evaluation only: the maintainers' own regression test, never shown to the agent.
                shutil.copytree(case / "tests", tree / "tests_heldout")
                result["heldout"] = engine.execute_tests(tree, backend, "heldout")
                event("Held-out maintainer test", "Ran the maintainers' regression test, unseen by the agent.", check=result["heldout"])
            # Evaluation only. Neither label nor reference fixes are supplied to ranking or proposals.
            expected = set(metadata.get("expected_symbols", []))
            expected_files = set(metadata.get("expected_files", []))
            result["rank_unit"] = "function" if expected else "file"
            result["source_rank"] = next((i for i,r in enumerate(ranking,1)
                    if (r["id"] in expected if expected else spans[r["id"]][0] in expected_files)), None)
    except Abstained as err:
        result.update(status="abstained",reason=str(err))
    except engine.Refused as err:
        result.update(status="blocked", reason=str(err))
    except Exception as err:
        result.update(status="failed",reason=str(err)[:1000])
    archive = engine.ROOT / "evaluation/upstream-checks/results.json"
    if result["diff"] and archive.is_file():
        captures = [x for x in json.loads(archive.read_text()) if x["id"] == result["id"] and x["base_sha"] == result["base_sha"]]
        signature = hashlib.sha256(result["diff"].encode()).hexdigest()
        original = next((c for c in captures if c["phase"] == "original"),None)
        patched = next((c for c in captures if c["patch_sha256"] == signature),None)
        if original and patched:
            result["upstream_suite"] = {"before":original["summary"],"after":patched["summary"],
                                        "conflict":"The frozen upstream suite reports a failure with this exact patch." if patched["exit_code"] else "","patch_sha256":signature}
            if patched["exit_code"] and result["status"] == "verified":
                result.update(status="needs_review",reason="A matching independent upstream run reported a failure.")
    result["elapsed_seconds"] = round(time.perf_counter()-start,4)
    return result


def reproduce_issue(tree, case, metadata, ranker, backend, result, event):
    """Swap in the project's existing passing suite, then have the agent add one failing test from the issue."""
    if not (case / "compatibility").is_dir():
        raise ValueError("Reproduce mode needs the project's existing passing tests.")
    shutil.rmtree(tree / "tests")
    shutil.copytree(case / "compatibility", tree / "tests")
    shutil.rmtree(tree / "compatibility")
    if os.getenv("PROOFPATCH_CONTAINER") != "1" and backend != "docker":
        raise engine.Refused("Agent-written tests must run in the isolated Docker backend.")
    green = engine.execute_tests(tree, backend, "existing")
    result["checks"].append(green)
    event("Existing suite", f'{green["tests"]} existing tests pass, yet the issue is reported. CI alone would not catch it.', check=green)
    if not green["passed"]:
        raise ValueError("The existing suite already fails; use the normal repair mode.")
    candidates, spans = engine.source_units(tree)
    package = next(iter(spans.values()))[0].split("/")[1]
    framework = "pytest" if (tree / "pytest.ini").is_file() else "unittest"
    target = tree / engine.REPRO
    state = {}

    def submit(code, expected):
        try:
            engine.check_repro_source(code, package)
        except engine.Refused as err:
            event("Test refused", str(err))
            return False, str(err), None
        target.write_text(code)
        check = engine.execute_tests(tree, backend, "before")
        ok, message = engine.repro_failure(check)
        if ok and check["tests"] <= green["tests"]:
            ok, message = False, "No new test ran."
        event("Proposed test", message, code=code, expected=expected, check=check)
        if ok:
            state["check"] = check
        else:
            target.unlink()
        return ok, message, check

    from .agent import write_repro
    issue = f'{metadata.get("title","")}\n{metadata.get("summary","")}'
    outcome = write_repro(tree, issue, candidates, spans, ranker, submit, event, framework)
    result["test_writer"] = outcome["usage"]
    if outcome["status"] != "reproduced":
        from .model import Abstained
        raise Abstained(outcome["reason"])
    reads = [e["detail"][5:] for e in result["events"] if e["step"] == "Agent read"]
    result["repro_test"] = {"path": engine.REPRO, "code": target.read_text(), "expected": outcome.get("expected", ""),
                            "read": list(dict.fromkeys(reads))[-6:]}
    event("Reproduced from issue", f'Frozen: {engine.REPRO}. {outcome["reason"]} A reviewer approves this test as the spec.')
    return state["check"]
