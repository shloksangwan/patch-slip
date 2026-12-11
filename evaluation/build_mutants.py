"""Build playground/mutants.json: single-line bugs that Click's own suite catches.

Run inside a Python 3.11 container with pytest installed, from the repository root:
  python -B evaluation/build_mutants.py
Keeps mutations that fail between 1 and 12 tests (a clear, focused failure), at most
one per function, spread across modules.
"""
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proofpatch.mutate import apply, candidates  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "playground"
MODULES = ["core.py", "types.py", "formatting.py", "parser.py", "utils.py", "decorators.py", "termui.py"]
PER_FUNCTION_TRIES = 2
LIMIT = 40

random.seed(7)
pool = []
for module in MODULES:
    rel = f"src/click/{module}"
    by_function = {}
    for m in candidates(ROOT / rel, rel):
        by_function.setdefault(m["function"], []).append(m)
    for function, items in by_function.items():
        random.shuffle(items)
        pool.extend(items[:PER_FUNCTION_TRIES])
random.shuffle(pool)

kept, seen = [], set()
for m in pool:
    if len(kept) >= LIMIT:
        break
    if m["function"] in seen:
        continue
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "p"
        shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns("mutants.json"))
        apply(tree, m)
        try:
            out = subprocess.run([sys.executable, "-B", "-m", "pytest"], cwd=tree, capture_output=True, text=True,
                                 env={"PYTHONPATH": str(tree / "src"), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                                 timeout=20).stdout
        except subprocess.TimeoutExpired:
            continue  # a mutation that hangs would stall a live demo
    failed = int((re.search(r"(\d+) failed", out) or [0, 0])[1])
    errors = int((re.search(r"(\d+) error", out) or [0, 0])[1])
    if 1 <= failed <= 12 and not errors:
        m["failing_tests"] = failed
        kept.append(m)
        seen.add(m["function"])
        print(f'kept {m["file"]}:{m["line"]} {m["function"]} ({m["kind"]}) -> {failed} failing', flush=True)

kept.sort(key=lambda m: (m["file"], m["line"]))
(ROOT / "mutants.json").write_text(json.dumps(kept, indent=2) + "\n")
print(len(kept), "mutants written")
