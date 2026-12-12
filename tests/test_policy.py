"""Release decisions should fail closed even when the requested behavior passes."""
import os
import subprocess
import sys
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

    def test_pytest_crash_inside_library_is_a_reproduction(self):
        out = ("tests/test_issue_repro.py:8: in test_x\n    p.to_info_dict()\nsrc/click/types.py:85: in to_info_dict\n"
               "    return self.name\nE   AttributeError: 'P' object has no attribute 'name'\n"
               "FAILED tests/test_issue_repro.py::test_x - AttributeError: 'P' object has no attribute 'name'\n1 failed, 5 passed")
        self.assertTrue(self.check(out))

    def test_crash_in_the_test_code_is_refused(self):
        out = ("tests/test_issue_repro.py:8: in test_x\n    int(None)\nE   TypeError: int() argument must be a string\n"
               "FAILED tests/test_issue_repro.py::test_x - TypeError: int() argument\n1 failed, 5 passed")
        self.assertFalse(self.check(out))

    def test_unittest_crash_inside_library_is_a_reproduction(self):
        out = ("test_x (test_issue_repro.T.test_x) ... ERROR\n\nTraceback (most recent call last):\n"
               '  File "<case>/tests/test_issue_repro.py", line 8, in test_x\n    p.to_info_dict()\n'
               '  File "<case>/src/click/types.py", line 85, in to_info_dict\n    return self.name\n'
               "AttributeError: 'P' object has no attribute 'name'\n\nFAILED (errors=1)")
        self.assertTrue(self.check(out))

    def test_import_error_is_never_a_reproduction(self):
        out = ('test_issue_repro (unittest.loader._FailedTest.test_issue_repro) ... ERROR\n'
               '  File "<case>/src/click/__init__.py", line 1, in <module>\nModuleNotFoundError: No module named x\n')
        self.assertFalse(self.check(out))


@unittest.skipUnless(sys.platform.startswith("linux") and os.geteuid() != 0, "needs Linux /proc and a non-root user")
class ControllerSecrets(unittest.TestCase):
    def peek(self, protect):
        controller = ("import os, subprocess, sys\n"
                      + ("from proofpatch.engine import protect_controller; protect_controller()\n" if protect else "")
                      + "child = 'import os; print(open(\"/proc/%d/environ\" % os.getppid()).read().count(\"PS_SECRET\"))'\n"
                      "r = subprocess.run([sys.executable, '-c', child], capture_output=True, text=True, env={'PATH': os.defpath})\n"
                      "print(r.stdout.strip() or r.stderr.strip().splitlines()[-1])\n")
        env = {**os.environ, "PS_SECRET": "x", "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        return subprocess.run([sys.executable, "-c", controller], capture_output=True, text=True, env=env).stdout

    def test_child_code_cannot_read_the_controller_environment(self):
        self.assertIn("1", self.peek(False))  # control: readable without protection
        self.assertIn("PermissionError", self.peek(True))
