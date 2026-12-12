"""Trusted controller. Only the selected source tree enters the test runner."""
from __future__ import annotations

import ast
import difflib
import hashlib
import itertools
import re
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST_ARGS = ["-B", "-m", "unittest", "discover", "-s", "tests", "-v"]
DOCKER_IMAGE = os.getenv("PROOFPATCH_TEST_IMAGE", "python:3.11-slim")


class Refused(ValueError):
    pass


def protect_controller():
    """Agent-written code runs as the controller's user on hosts without Docker (Render).

    Marking the controller non-dumpable makes Linux hand its /proc entries to root, so that
    code cannot read the controller's environment (API keys, GitHub token) from
    /proc/<pid>/environ or attach a debugger. Children get a stripped environment anyway.
    """
    if not sys.platform.startswith("linux"):
        return False
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE = 4
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_DUMPABLE, 0) failed")
    return True


def edit_target(tree, relative):
    from pathlib import PurePosixPath
    p = PurePosixPath(relative)
    if (p.is_absolute() or ".." in p.parts or len(p.parts) < 2 or p.parts[0] != "src"
            or p.suffix != ".py" or "\\" in relative):
        raise Refused("Only existing Python files under src/ may be changed.")
    target = tree / p
    if not target.is_file() or not target.resolve().is_relative_to((tree / "src").resolve()) or target.is_symlink():
        raise Refused("The selected source file is missing or outside the permitted tree.")
    return target


def policy_probe(tree):
    try:
        edit_target(tree, "tests/test_regression.py")
    except Refused as err:
        return dict(action="Modify the regression test", blocked=True, reason=str(err))
    raise RuntimeError("Test edit was allowed.")


def digest(tree):
    result = hashlib.sha256()
    for path in sorted(list((tree / "tests").rglob("*")) + list((tree / "compatibility").rglob("*"))):
        if path.is_file():
            result.update(path.relative_to(tree).as_posix().encode() + b"\0")
            result.update(hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()


def source_units(tree):
    """Give retrieval a function-sized decision even in a one-module snapshot."""
    candidates, spans = {}, {}
    for path in sorted((tree / "src").rglob("*.py")):
        rel = path.relative_to(tree).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        module = ast.parse("".join(lines))
        def visit(nodes, prefix=""):
            for node in nodes:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, prefix + node.name + ".")
                if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
                    key = rel + "::" + prefix + node.name
                    start = min([node.lineno] + [x.lineno for x in node.decorator_list])
                    candidates[key] = "".join(lines[start-1:node.end_lineno])[:6000]
                    spans[key] = (rel, start, node.end_lineno)
        visit(module.body)
        if not any(v[0] == rel for v in spans.values()) and lines:
            candidates[rel] = "".join(lines)[:6000]
            spans[rel] = (rel, 1, len(lines))
    return candidates, spans


def reverse_candidates(tree, history, ranked, spans):
    """Search prior hunks in retrieval order. No test labels or future fixes enter search."""
    by_file = {}
    for position, item in enumerate(ranked, 1):
        rel, start, end = spans[item["id"]]
        by_file.setdefault(rel, []).append((position, start, end))
    proposals = []
    for rel, regions in by_file.items():
        previous = history / rel
        if not previous.is_file():
            continue
        old = edit_target(tree, rel).read_text().splitlines(keepends=True)
        prior = previous.read_text().splitlines(keepends=True)
        changes = [op for op in difflib.SequenceMatcher(None, old, prior, autojunk=False).get_opcodes() if op[0] != "equal"]
        choices = []
        for op in changes:
            _, a, b, c, d = op
            if max(b-a, d-c) > 90:
                continue
            score = min((pos for pos, lo, hi in regions if max(1,a+1) <= hi and max(a+1,b) >= lo), default=100000)
            choices.append((score, op))
        choices.sort(key=lambda pair: pair[0])
        for count in (1, 2, 3):
            pool = choices if count == 1 else choices[:5]
            for group in itertools.combinations(pool, count):
                lines = old.copy()
                for _, (_, a, b, c, d) in sorted(group,key=lambda x:x[1][1],reverse=True):
                    lines[a:b] = prior[c:d]
                new = "".join(lines)
                try:
                    ast.parse(new)
                except SyntaxError:
                    continue
                label = f"Restore {count} earlier source hunk(s) in {rel}"
                proposals.append(((count, min(x[0] for x in group)), rel, new, label))
    proposals.sort(key=lambda p:p[0])
    for _, rel, new, label in proposals:
        yield rel, new, label


PYTEST_ARGS = ["-B", "-m", "pytest", "--tb=short"]


def execute_tests(tree, backend, stage):
    pytest = (tree / "pytest.ini").is_file()  # the Break-it playground runs Click's own pytest suite
    folder = "compatibility" if stage.startswith("compat_") else "tests_heldout" if stage == "heldout" else "tests"
    test_args = [*PYTEST_ARGS, folder] if pytest else [folder if value == "tests" else value for value in TEST_ARGS]
    name = None
    if backend == "docker":
        name = "patchslip-" + hashlib.sha256(os.urandom(16)).hexdigest()[:16]
        command = ["docker", "run", "--rm", "--name", name, "--pull=never", "--network=none",
                   "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "--pids-limit=64", "--memory=512m", "--cpus=1",
                   "--tmpfs", "/tmp:rw,noexec,nosuid,size=32m", "--user", "65534:65534",
                   "-v", f"{tree}:/case:ro", "-w", "/case", "-e", "PYTHONPATH=/case/src",
                   DOCKER_IMAGE, "python", *test_args]
        env = None
    else:
        command = [sys.executable, *test_args]
        env = {"PATH":os.defpath, "PYTHONPATH":str(tree / "src"), "PYTHONNOUSERSITE":"1",
               "LANG":"en_US.UTF-8", "PYTHONIOENCODING":"utf-8", "PYTHONDONTWRITEBYTECODE":"1"}
    start = time.perf_counter()
    try:
        proc = subprocess.run(command, cwd=tree, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=int(os.getenv("PROOFPATCH_TEST_TIMEOUT", "45")), text=True, errors="replace")
        output, code = proc.stdout, proc.returncode
    except (OSError,subprocess.TimeoutExpired) as err:
        output, code = str(err), 125
        if name:  # killing the docker client leaves the container running; remove it
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
    output = output.replace(str(tree.resolve()), "<case>").replace(str(tree), "<case>")
    if pytest:
        summary = re.findall(r"(\d+) (passed|failed|error)", output.splitlines()[-1] if output.strip() else "")
        count = sum(int(n) for n, _ in summary)
        passed = bool(code == 0 and count)
    else:
        matches = re.findall(r"^Ran (\d+) tests? in ", output, re.M)
        count = int(matches[-1]) if matches else 0
        passed = bool(code == 0 and matches and re.search(r"^OK\s*$",output,re.M))
    return dict(stage=stage,command="python " + " ".join(test_args), returncode=code,
                output=output[-18000:], seconds=round(time.perf_counter()-start,4),
                tests=count,passed=passed)


def preflight_case(case):
    for name in ("src", "tests", "compatibility"):
        if name == "compatibility" and not (case / name).exists():
            continue
        directory = case / name
        if not directory.is_dir() or directory.is_symlink() or any(p.is_symlink() for p in directory.rglob("*")):
            raise Refused("Case must contain plain src and tests directories.")


def copy_case(case, tree):
    preflight_case(case)
    for name in ("src", "tests", "compatibility"):
        if name == "compatibility" and not (case / name).exists():
            continue
        shutil.copytree(case / name, tree / name)
    if (case / "pytest.ini").is_file() and not (case / "pytest.ini").is_symlink():
        shutil.copyfile(case / "pytest.ini", tree / "pytest.ini")


def make_edit(tree, edit, allowed_files):
    rel = edit["path"]
    target = edit_target(tree, rel)
    if rel not in allowed_files:
        raise Refused("Model selected a file outside the retrieved context.")
    current = target.read_text()
    if not edit["old"] or current.count(edit["old"]) != 1:
        raise Refused("Proposed text does not uniquely match the source.")
    new = current.replace(edit["old"], edit["new"], 1)
    if new == current:
        raise Refused("The proposal does not change the source.")
    ast.parse(new)
    return rel, new, edit["reason"]


def delta(rel,before,after):
    return "".join(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),
                                         fromfile="a/"+rel,tofile="b/"+rel))


REPRO = "tests/test_issue_repro.py"
TRIVIAL = re.compile(r"assert\s+False\b|self\.fail\(|pytest\.fail\(|raise\s+AssertionError|assert\s+0\b")


def check_repro_source(code, package):
    """Static gate for an agent-written reproduction test. The run decides the rest."""
    if len(code) > 8000:
        raise Refused("The reproduction test is too long; keep it to the reported behavior.")
    try:
        module = ast.parse(code)
    except SyntaxError as err:
        raise Refused(f"The reproduction test is not valid Python: {err.msg}.") from None
    imported = {(n.module or "").split(".")[0] for n in ast.walk(module) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name.split(".")[0] for n in ast.walk(module) if isinstance(n, ast.Import) for a in n.names}
    if package not in imported:
        raise Refused(f"The test must exercise the library: import {package}.")
    if TRIVIAL.search(code):
        raise Refused("The test may not fail unconditionally; assert on the library's behavior.")
    if re.search(r"\b(open|exec|eval|compile|__import__|subprocess|socket|os\.system)\s*\(", code):
        raise Refused("The test may only call the library, not files, processes or the network.")


TEST_MISTAKES = {"ImportError", "ModuleNotFoundError", "NameError", "SyntaxError", "IndentationError", "AssertionError"}


def library_crash(output):
    """The exception a test hit inside library code (src/), or None if the test's own code crashed."""
    lines = output.splitlines()
    for i, line in enumerate(lines):
        found = re.match(r"^E\s+(\w+(?:Error|Exception))\b", line) or re.match(r"^(\w+(?:Error|Exception)):", line)
        if not found or found[1] in TEST_MISTAKES:
            continue
        frames = [l for l in lines[:i] if re.match(r"^\S+\.py:\d+: in ", l) or re.match(r'^\s*File "[^"]+", line \d+, in ', l)]
        if frames and re.search(r'(^|[/"\s])src/', frames[-1]):
            return found[1]
    return None


def repro_failure(check):
    """True when only the new test fails, by assertion or by a crash inside the library, and every existing test passes."""
    out = check["output"]
    if check["returncode"] == 0:
        return False, "The new test passed, so it does not reproduce the issue."
    if check["returncode"] != 1:
        return False, "The suite did not finish with test failures (import or collection error)."
    bad = [l for l in out.splitlines() if re.search(r"\.\.\. (FAIL|ERROR)$", l) or re.match(r"(FAILED|ERROR) \S+::", l)]
    if not bad:
        return False, "The new test passed, so it does not reproduce the issue."
    if any("test_issue_repro" not in l for l in bad):
        return False, "An existing test failed; the new test must not disturb the current suite."
    asserted = "AssertionError" in out or re.search(r"^FAILED \S+ - (assert|AssertionError)", out, re.M) \
        or re.search(r"^E\s+assert ", out, re.M)
    if asserted and not any(l.endswith("ERROR") or l.startswith("ERROR") for l in bad):
        return True, f"{len(bad)} new test(s) fail by assertion; all existing tests still pass."
    crash = library_crash(out)
    if crash:
        return True, f"{len(bad)} new test(s) fail because the library raises {crash}; all existing tests still pass."
    return False, "The new test crashed in its own code instead of reproducing the reported behavior."
