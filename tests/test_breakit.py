"""Break it: planted bugs fail Click's suite; restoring the line fixes it. PR safety rules."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proofpatch import breakit, engine, github_pr

HAS_PYTEST = importlib.util.find_spec("pytest") is not None


class Catalog(unittest.TestCase):
    def test_catalog_entries_match_playground_source(self):
        catalog = breakit.catalog()
        self.assertGreaterEqual(len(catalog), 20)
        for m in catalog.values():
            line = (breakit.PLAYGROUND / m["file"]).read_text().splitlines()[m["line"] - 1]
            self.assertEqual(line, m["old"], m["id"])
            self.assertNotEqual(m["old"], m["new"])

    def test_unknown_ids_are_refused(self):
        for bad in ("break-0000000000", "break-../../etc", "wrapped-help"):
            with self.assertRaises(KeyError):
                breakit.mutant_for(bad)

    def test_agent_metadata_does_not_reveal_location(self):
        case_id = breakit.PREFIX + next(iter(breakit.catalog()))
        with tempfile.TemporaryDirectory() as tmp:
            case = breakit.materialize(case_id, Path(tmp))
            meta = (case / "case.json").read_text()
        planted = breakit.mutant_for(case_id)
        import json
        visible = json.loads(meta)
        self.assertNotIn(planted["function"], visible["title"] + visible["summary"])

    @unittest.skipUnless(HAS_PYTEST, "pytest is installed in the container image")
    def test_planted_bug_fails_and_original_line_passes(self):
        case_id = breakit.PREFIX + sorted(breakit.catalog())[0]
        planted = breakit.mutant_for(case_id)
        with tempfile.TemporaryDirectory() as tmp:
            case = breakit.materialize(case_id, Path(tmp))
            tree = Path(tmp) / "tree"
            engine.copy_case(case, tree)
            before = engine.execute_tests(tree, "local", "before")
            self.assertEqual(before["returncode"], 1)
            self.assertFalse(before["passed"])
            path = tree / planted["file"]
            path.write_text(path.read_text().replace(planted["new"] + "\n", planted["old"] + "\n", 1))
            after = engine.execute_tests(tree, "local", "after")
            self.assertTrue(after["passed"], after["output"][-500:])
            self.assertEqual(before["tests"], after["tests"])


class PullRequestSafety(unittest.TestCase):
    meta = {"upstream": "https://github.com/pallets/click", "base_sha": "a" * 40, "upstream_package_path": "src/click/"}
    result = {"id": "empty-default", "repaired_file": "src/click/core.py", "title": "t", "reason": "r",
              "decision": {"verdict": "Accept"}, "diff": ""}

    def test_refuses_upstream_repository(self):
        with mock.patch.dict(os.environ, {"PROOFPATCH_PR_REPO": "pallets/click", "GITHUB_TOKEN": "x"}):
            with self.assertRaisesRegex(github_pr.PRError, "upstream"):
                github_pr.open_pr(self.meta, self.result, b"", b"", "f" * 64)

    def test_refuses_repository_that_is_not_a_fork(self):
        with mock.patch.dict(os.environ, {"PROOFPATCH_PR_REPO": "someone/click", "GITHUB_TOKEN": "x"}), \
                mock.patch.object(github_pr, "_call", return_value={"fork": False}):
            with self.assertRaisesRegex(github_pr.PRError, "fork"):
                github_pr.open_pr(self.meta, self.result, b"", b"", "f" * 64)

    def test_unconfigured_without_token(self):
        with mock.patch.dict(os.environ, {"PROOFPATCH_PR_REPO": "someone/click", "GITHUB_TOKEN": ""}):
            self.assertEqual(github_pr.pr_repo(), "")

    def test_paths_map_to_upstream_layout(self):
        self.assertEqual(github_pr.upstream_path({"upstream_package_path": "click/"}, "src/click/formatting.py"),
                         "click/formatting.py")
        with self.assertRaises(github_pr.PRError):
            github_pr.upstream_path(self.meta, "tests/test_x.py")


if __name__ == "__main__":
    unittest.main()
