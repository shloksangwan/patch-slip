"""Turn a catalog mutation into a case directory the normal runner can repair."""
from __future__ import annotations

import json
import re
import shutil
from functools import lru_cache
from pathlib import Path

from .engine import ROOT
from .mutate import apply

PLAYGROUND = ROOT / "playground"
PREFIX = "break-"
ID = re.compile(r"^break-([a-f0-9]{10})$")


@lru_cache(maxsize=1)
def catalog() -> dict:
    path = PLAYGROUND / "mutants.json"
    return {m["id"]: m for m in json.loads(path.read_text())} if path.is_file() else {}


def mutant_for(case_id: str) -> dict:
    match = ID.match(case_id or "")
    if not match or match[1] not in catalog():
        raise KeyError("Unknown planted bug.")
    return catalog()[match[1]]


def is_break(case_id: str) -> bool:
    return bool(ID.match(case_id or ""))


def materialize(case_id: str, dest: Path) -> Path:
    """Copy the healthy playground, plant one bug and write case metadata.

    The metadata the agent reads (title and summary) does not say where the bug is.
    """
    mutant = mutant_for(case_id)
    case = dest / case_id
    case.mkdir(parents=True)
    for name in ("src", "tests"):
        shutil.copytree(PLAYGROUND / name, case / name)
    shutil.copyfile(PLAYGROUND / "pytest.ini", case / "pytest.ini")
    apply(case, mutant)
    revision = json.loads((PLAYGROUND / "revision.json").read_text())
    meta = {
        "id": case_id,
        "title": "A judge planted a bug in Click",
        "summary": "Click's own test suite fails after an unknown one-line change. Find and fix the cause.",
        "upstream": revision["upstream"],
        "issue_url": "",
        "base_sha": revision["sha"],
        "fix_sha": "",
        "previous_sha": "",
        "upstream_package_path": revision["path"],
        "expected_files": [mutant["file"]],
        "expected_symbols": [f'{mutant["file"]}::{mutant["function"]}'],
        "planted": {k: mutant[k] for k in ("id", "file", "function", "line", "kind", "description", "old", "new")},
    }
    (case / "case.json").write_text(json.dumps(meta, indent=2))
    return case


def public_catalog() -> list:
    return [{"case_id": PREFIX + m["id"], **{k: m[k] for k in ("file", "function", "line", "kind", "description",
                                                               "old", "new", "failing_tests")}}
            for m in catalog().values()]
