"""Release decisions should fail closed even when the requested behavior passes."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proofpatch import engine
from proofpatch.runner import run


class PolicyTests(unittest.TestCase):
    def test_path_escape_and_test_edit_are_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory)
            (tree/"src").mkdir()
            (tree/"tests").mkdir()
            test_file = tree/"tests/test_original.py"
            test_file.touch()
            (tree/"src/redirect.py").symlink_to(test_file)
            for target in ("src/../tests/test_original.py","tests/test_original.py","src/redirect.py",str(test_file)):
                with self.subTest(target=target), self.assertRaises(engine.Refused):
                    engine.edit_target(tree, target)

    def test_previously_passing_upstream_assertion_vetoes_a_targeted_pass(self):
        result = run(engine.ROOT/"cases/wrapped-help")
        self.assertEqual(result["status"], "needs_review", result["reason"])
        checks = {c["stage"]:c for c in result["checks"]}
        self.assertTrue(checks["compat_before"]["passed"])
        self.assertTrue(checks["after"]["passed"])
        self.assertFalse(checks["compat_after"]["passed"])
        self.assertTrue(result["diff"])

    def test_untrusted_model_output_requires_isolated_backend(self):
        with mock.patch.dict(os.environ, {"PROOFPATCH_CONTAINER": "0"}):
            result = run(engine.ROOT/"cases/boolean-option",strategy="model",backend="local")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["checks"], [])


class ReproGate(unittest.TestCase):
    def check(self, output, code=1):
        from proofpatch.engine import repro_failure
        return repro_failure({"returncode": code, "output": output})[0]

    def test_pytest_plain_assert_counts_as_reproduction(self):
        out = "E   assert '' == '\"\"'\nFAILED tests/test_issue_repro.py::test_x - assert '' == '\"\"'\n1 failed, 5 passed"
        self.assertTrue(self.check(out))

    def test_pytest_crash_is_refused(self):
        out = "E   TypeError: bad\nFAILED tests/test_issue_repro.py::test_x - TypeError: bad\n1 failed, 5 passed"
        self.assertFalse(self.check(out))

    def test_existing_test_failure_is_refused(self):
        out = "FAILED tests/test_basic.py::test_y - assert 1 == 2\nFAILED tests/test_issue_repro.py::test_x - assert 0\n"
        self.assertFalse(self.check(out))
