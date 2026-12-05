"""Read Python snapshots from local Git objects without checking out a branch."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def snapshot(repo, revision, package, target):
    listing = git(repo, "ls-tree", "-rz", revision, "--", package)
    count = total = 0
    package_path = PurePosixPath(package)
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t",1)
        mode, kind, object_id = meta.split()
        path = PurePosixPath(name.decode())
        if mode not in (b"100644",b"100755") or kind != b"blob" or path.suffix != ".py":
            continue
        relative = path.relative_to(package_path.parent)
        if ".." in relative.parts or relative.is_absolute():
            raise ValueError("Invalid package path in Git tree.")
        data = git(repo, "cat-file", "blob", object_id.decode())
        count += 1
        total += len(data)
        if total > 8_000_000 or count > 1500:
            raise ValueError("The selected package exceeds the Python snapshot budget.")
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    if not count:
        raise ValueError(f"No Python files found at {package} in {revision[:10]}.")


def materialize(repo, package, base, previous, tests, dest):
    for name in (base, previous):
        if not re.fullmatch(r"[0-9a-fA-F]{7,40}", name):
            raise ValueError("Pass commit hashes for --base and --previous.")
    package_path = PurePosixPath(package)
    if (not package_path.parts or package_path.is_absolute() or ".." in package_path.parts or
            any(not re.fullmatch(r"[\w.-]+",part) for part in package_path.parts)):
        raise ValueError("--package must name a relative package directory.")
    base, previous = [git(repo,"rev-parse","--verify",s+"^{commit}").decode().strip() for s in (base,previous)]
    if previous == base or subprocess.run(["git","-C",str(repo),"merge-base","--is-ancestor",previous,base]).returncode:
        raise ValueError("--previous must be a strict ancestor of --base.")
    if not tests.is_dir() or tests.is_symlink() or any(p.is_symlink() for p in tests.rglob("*")):
        raise ValueError("--tests must be a directory without symbolic links.")
    case = dest / "custom"
    snapshot(repo,base,package,case/"src")
    snapshot(repo,previous,package,dest/"previous"/"src")
    shutil.copytree(tests,case/"tests",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    (case/"case.json").write_text(json.dumps({
        "id":"custom", "title":f"{package_path.name} at {base[:9]}",
        "summary":"Local Git history evaluated against the supplied regression suite.",
        "base_sha":base, "previous_sha":previous}))
    return case
