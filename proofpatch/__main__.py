"""Reproduce a regression, propose a repair and write a portable evidence report."""
from __future__ import annotations

import argparse
import json
import os
import sys
import subprocess
import tempfile
from pathlib import Path

from .engine import ROOT
from .gitinput import materialize
from .report import render_report
from .runner import run


def execute(args, cases, backend, history=None):
    args.out.mkdir(parents=True, exist_ok=True)
    runs = []
    for case in cases:
        for ranker in (["lexical","sie"] if args.ranker == "compare" else [args.ranker]):
            print(f"Running {case.name} ({args.strategy}, {ranker}) ...", flush=True)
            result = run(case, ranker, args.strategy, backend, args.budget, history, reproduce=args.reproduce)
            runs.append(result)
            print(f'  {result["status"]}: {result["reason"]}', flush=True)
            for filename, content in (("evidence.json",json.dumps(runs, indent=2)),
                                      ("index.html",render_report(runs))):
                with tempfile.NamedTemporaryFile(mode="w", dir=args.out, delete=False,encoding="utf-8") as stream:
                    stream.write(content)
                Path(stream.name).replace(args.out / filename)
    print("Report:", (args.out / "index.html").resolve())
    statuses = {result["status"] for result in runs}
    if statuses == {"verified"}:
        return 0
    return 2 if statuses <= {"verified","needs_review"} else 1


def main():
    parser = argparse.ArgumentParser(prog="python -m proofpatch", description=__doc__)
    parser.add_argument("--case", default="all", help="Bundled case name, or all")
    parser.add_argument("--ranker", choices=("lexical","sie","compare"), default="sie")
    parser.add_argument("--strategy", choices=("history","agent","model"), default="history")
    parser.add_argument("--backend", choices=("local","docker"))
    parser.add_argument("--out", type=Path, default=Path("runs/latest"))
    parser.add_argument("--budget", type=int, default=24)
    parser.add_argument("--reproduce", action="store_true",
                        help="Agent strategy only: start from the green existing suite and write a failing test from the issue first")
    group = parser.add_argument_group("test a local Git repository")
    group.add_argument("--repo", type=Path, help="Existing local Git checkout")
    group.add_argument("--package", help="Package directory within the repository, e.g. src/click")
    group.add_argument("--base", help="Commit with failing behavior")
    group.add_argument("--previous", help="An earlier ancestor commit")
    group.add_argument("--tests", type=Path, help="Directory of dependency-free unittest cases")
    args = parser.parse_args()
    if not 1 <= args.budget <= 80:
        parser.error("Trial budget must be between 1 and 80.")
    git_args = (args.repo,args.package,args.base,args.previous,args.tests)
    if any(git_args) and not all(git_args):
        parser.error("Custom runs require --repo, --package, --base, --previous and --tests.")
    if args.repo:
        if args.backend == "local" or args.case != "all":
            parser.error("Custom runs use Docker and take their cases from --tests.")
        with tempfile.TemporaryDirectory(prefix="proofpatch-git-") as name:
            dest = Path(name)
            try:
                case = materialize(args.repo,args.package,args.base,args.previous,args.tests,dest)
            except (ValueError, OSError, subprocess.CalledProcessError) as err:
                parser.error(str(err))
            return execute(args,[case],"docker",dest/"previous")
    available = sorted(p.parent for p in (ROOT/"cases").glob("*/case.json"))
    chosen = [case for case in available if args.case == "all" or case.name == args.case]
    if not chosen:
        parser.error("No matching case. Available: " + ", ".join(p.name for p in available))
    backend = args.backend or ("docker" if args.strategy in ("model","agent") and os.getenv("PROOFPATCH_CONTAINER") != "1" else "local")
    return execute(args, chosen, backend)


if __name__ == "__main__":
    sys.exit(main())
