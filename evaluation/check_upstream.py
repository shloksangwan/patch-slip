"""Replay a Patch Slip evidence file against Click's historical test suites.

Run inside a throwaway Python 3.9 environment with pytest 6.2.5. The two
arguments are a local clone of pallets/click and the evidence.json to verify.
The process returns 1 if an original or patched suite has an unexpected failure.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def historical_suite(repo, revision, stage):
    resources = ["tests", "setup.cfg", "docs/conf.py"]
    names = subprocess.check_output([
        "git", "-C", str(repo), "ls-tree", "-r", "--name-only", revision, "--", *resources
    ], text=True)
    for name in names.splitlines():
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(subprocess.check_output(["git", "-C", str(repo), "show", f"{revision}:{name}"]))


def compare(repo, evidence, output):
    project = Path(__file__).resolve().parents[1]
    reports = []
    status = 0
    output.mkdir(parents=True, exist_ok=True)
    for record_file in sorted((project / "cases").glob("*/case.json")):
        record = json.loads(record_file.read_text())
        case = record["id"]
        run = next(r for r in evidence if r["id"] == case)
        if not run.get("diff") or run["base_sha"] != record["base_sha"]:
            raise ValueError(f"Missing patch or base revision mismatch for {case}")
        for phase in ["original", "patched"]:
            with tempfile.TemporaryDirectory(prefix="proofpatch-pytest-") as directory:
                stage = Path(directory)
                historical_suite(repo, record["base_sha"], stage)
                shutil.copytree(record_file.parent / "src", stage / "src")
                if phase == "patched":
                    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"],
                                   input=run["diff"], text=True, cwd=stage, check=True)
                env = dict(os.environ, PYTHONPATH=str(stage / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                           PYTHONDONTWRITEBYTECODE="1", PYTHONWARNINGS="ignore", LC_ALL="en_US.UTF-8")
                result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                         "--tb=short", "tests"], cwd=stage, env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
                log = result.stdout.replace(str(stage), "$CHECKOUT")
                log_path = output / f"{case}-{phase}.log"
                log_path.write_text(log)
                summary = log.strip().splitlines()[-1]
                print(case, phase, summary, flush=True)
                reports.append({"id": case, "phase": phase, "base_sha": record["base_sha"],
                                "patch_sha256": hashlib.sha256(run["diff"].encode()).hexdigest() if phase == "patched" else None,
                                "summary": summary, "exit_code": result.returncode, "log": log_path.name})
                status |= bool(result.returncode)
    (output / "results.json").write_text(json.dumps(reports, indent=2) + "\n")
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mirror", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--out", type=Path, default=Path("upstream-results"))
    args = parser.parse_args()
    sys.exit(compare(args.mirror.resolve(), json.loads(args.evidence.read_text()), args.out))
