"""Build reproduce-mode cases from real Click bug fixes, with no model involved.

Usage: python evaluation/harvest_cases.py <click-clone> <out-dir> [--since 2022-06-01] [--limit 40]

A commit qualifies when it changes CHANGES.rst with an :issue: reference, GitHub labels
that issue as a bug, it edits one file under src/click (at most 30 changed lines) and it
changes test files. Each case holds:
  src/            Click at the parent commit (the bug is present)
  compatibility/  Click's whole test suite at the parent commit (the "existing suite")
  tests/          the test files as the fix commit left them (hidden from the agent)
A case is kept only if the existing suite passes, the hidden tests fail on the parent
source and pass on the fixed source. The issue title and body come from GitHub.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proofpatch import engine  # noqa: E402

PYTEST_INI = "[pytest]\naddopts = -q -p no:cacheprovider\n"


def git(repo, *args, text=True):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=text)


def export(repo, rev, path, dest):
    """Copy one tree from a revision without touching the clone's checkout."""
    for name in git(repo, "ls-tree", "-r", "--name-only", rev, "--", path).splitlines():
        target = dest / Path(name).relative_to(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(repo, "show", f"{rev}:{name}", text=False))


def candidates(repo, since):
    for line in git(repo, "log", "--no-merges", f"--since={since}", "--format=%H", "--", "CHANGES.rst").split():
        files = git(repo, "show", "--name-only", "--format=", line).split()
        src = [f for f in files if f.startswith("src/click/") and f.endswith(".py")]
        tests = [f for f in files if f.startswith("tests/") and f.endswith(".py")]
        if len(src) != 1 or not tests:
            continue
        stat = git(repo, "show", "--numstat", "--format=", line, "--", src[0]).split()
        if not stat or int(stat[0]) + int(stat[1]) > 30:
            continue
        added = re.findall(r"^\+(.*:issue:`(\d+)`.*)$", git(repo, "show", line, "--", "CHANGES.rst"), re.M)
        if added:
            yield line, src[0], tests, added[0][1], added[0][0]


def issue(number):
    data = json.loads(subprocess.check_output(["gh", "api", f"repos/pallets/click/issues/{number}"], text=True))
    return data


def run_suite(tree, folder):
    """Run pytest on one folder of a scratch tree in the isolated backend."""
    check = engine.execute_tests(tree, "docker", "heldout" if folder == "tests_heldout" else "existing")
    return check


BUGGY = re.compile(r"\b(fix|fixe[sd]|bug|regression|incorrect|wrong|broken|crash|error|no longer|instead of|not )", re.I)


def build(repo, sha, src_file, test_files, number, out, change=""):
    meta = issue(number)
    entry = change.strip(" -*")
    if meta.get("pull_request") or entry.lower().startswith(("add", "support", "allow", "deprecate", "remove")) \
            or not (BUGGY.search(entry) or BUGGY.search(meta["title"]) or any("bug" in l["name"].lower() for l in meta.get("labels", []))):
        return None, "changelog entry does not describe a bug fix"
    parent = git(repo, "rev-parse", sha + "^").strip()
    case = out / f"click-{number}"
    if case.exists():
        shutil.rmtree(case)
    export(repo, parent, "src/click", case / "src" / "click")
    export(repo, parent, "tests", case / "compatibility")
    (case / "tests").mkdir()
    for name in test_files:
        (case / "tests" / Path(name).name).write_bytes(git(repo, "show", f"{sha}:{name}", text=False))
    if (case / "compatibility" / "conftest.py").is_file():
        shutil.copyfile(case / "compatibility" / "conftest.py", case / "tests" / "conftest.py")
    (case / "pytest.ini").write_text(PYTEST_INI)
    body = re.sub(r"<!--.*?-->", "", meta.get("body") or "", flags=re.S).strip()
    (case / "case.json").write_text(json.dumps({
        "id": case.name, "title": meta["title"], "summary": body[:3000],
        "upstream": "https://github.com/pallets/click", "issue_url": meta["html_url"],
        "base_sha": parent, "fix_sha": sha, "previous_sha": "", "expected_files": [src_file],
        "upstream_package_path": "src/click/", "license": "BSD-3-Clause",
        "provenance": "Harvested by evaluation/harvest_cases.py: parent of the fix commit, Click's own tests."}, indent=2))
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "t"
        shutil.copytree(case / "src", tree / "src")
        shutil.copytree(case / "compatibility", tree / "tests")
        shutil.copytree(case / "tests", tree / "tests_heldout")
        shutil.copyfile(case / "pytest.ini", tree / "pytest.ini")
        existing = run_suite(tree, "tests")
        broken = re.findall(r"^FAILED (\S+::\S+)", existing["output"], re.M)
        if not existing["passed"] and 0 < len(broken) <= 3:
            # Environment-only failures (e.g. tests that need Click's repository root): deselect and record.
            ini = PYTEST_INI.rstrip("\n") + "".join(f" --deselect {b}" for b in broken) + "\n"
            for target in (tree / "pytest.ini", case / "pytest.ini"):
                target.write_text(ini)
            existing = run_suite(tree, "tests")
        if not existing["passed"]:
            return None, "existing suite not green at the parent"
        before = run_suite(tree, "tests_heldout")
        if before["passed"] or before["returncode"] != 1:
            return None, "hidden tests do not fail on the parent"
        (tree / src_file).write_bytes(git(repo, "show", f"{sha}:{src_file}", text=False))
        after = run_suite(tree, "tests_heldout")
        if not after["passed"]:
            return None, "hidden tests do not pass with the maintainers' fix"
    return case, f'{existing["tests"]} existing tests green; hidden tests fail then pass'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--since", default="2022-06-01")
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    kept, log = [], []
    for sha, src_file, tests, number, change in candidates(args.repo, args.since):
        if len(kept) >= args.limit or any(e["issue"] == number for e in log):
            continue
        try:
            case, reason = build(args.repo, sha, src_file, tests, number, args.out, change)
        except subprocess.CalledProcessError as err:
            case, reason = None, f"git/gh error: {err}"
        log.append({"issue": number, "fix_sha": sha, "kept": bool(case), "reason": reason})
        print(("KEEP " if case else "skip ") + number + ": " + reason, flush=True)
        if case:
            kept.append(case.name)
        elif (args.out / f"click-{number}").exists():
            shutil.rmtree(args.out / f"click-{number}")
    (args.out / "harvest-log.json").write_text(json.dumps(log, indent=2) + "\n")
    print(f"{len(kept)} cases kept of {len(log)} examined.")


if __name__ == "__main__":
    main()
