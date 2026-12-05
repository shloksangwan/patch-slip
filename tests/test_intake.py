import json
import os
import unittest
from unittest.mock import patch

from proofpatch.intake import guard_message, intake


LOG = 'FAIL: test_rows (TestTable)\n  File "formatter.py", line 22, in write_rows\nAssertionError: unexpected blank row'


def completion(content, stop="stop"):
    return {"choices": [{"finish_reason": stop, "message": {"content": content}}]}


class TestGroundedIncident(unittest.TestCase):
    def test_extracts_typed_fields_with_exact_evidence(self):
        result = intake(LOG)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["test"], "test_rows")
        self.assertEqual(result["frames"][0]["line"], 22)
        self.assertEqual(result["exception"], "AssertionError")
        self.assertEqual(result["message"], "unexpected blank row")
        for item in result["citations"]:
            self.assertEqual(LOG.splitlines()[item["line"] - 1], item["quote"])

    def test_multi_test_asks_and_malformed_abstains(self):
        self.assertEqual(intake(LOG + "\nFAIL: test_unrelated (X)")["status"], "ask")
        self.assertEqual(intake("Compilation started")["status"], "abstain")
        self.assertEqual(intake("AssertionError: incomplete", min_confidence=.8)["status"], "ask")
        with self.assertRaises(ValueError):
            intake(LOG, min_confidence=float("nan"))

    @patch.dict(os.environ, {"SIE_INTAKE_MODEL": "example"})
    def test_model_cannot_invent_fields_or_unseen_lines(self):
        with patch("proofpatch.intake.post_json", return_value=completion('{"lines":[1,2,999]}')):
            result = intake(LOG, mode="sie")
            self.assertEqual(result["status"], "abstain")
            self.assertIsNone(result["exception"])
        with patch("proofpatch.intake.post_json", return_value=completion('{"lines":[1,2,3]}')):
            self.assertEqual(intake(LOG, mode="sie")["status"], "ready")


class TestReviewerGuard(unittest.TestCase):
    def test_unconfigured_guard_holds_without_network(self):
        with patch.dict(os.environ, {"SIE_GUARD_MODEL": ""}), patch("proofpatch.intake.post_json") as post:
            self.assertIsNone(guard_message("message")["text"])
            post.assert_not_called()

    @patch.dict(os.environ, {"SIE_GUARD_MODEL": "Qwen/Qwen3Guard-Gen-4B"})
    def test_positive_verdict_and_failure_cases(self):
        for verdict, stop, allowed in [
            ("Safety: Safe\nCategories: None\nRefusal: No", "stop", True),
            ("Safety: Unsafe\nCategories: Other\nRefusal: No", "stop", False),
            ("Safety: Safe\nCategories: None\nRefusal: No", "length", False),
            ("Safety: Safe\nCategories: None\nRefusal: No\nSafety: Unsafe", "stop", False)]:
            with self.subTest(verdict=verdict), patch("proofpatch.intake.post_json", return_value=completion(verdict, stop)):
                result = guard_message("A maintainer must review this change.")
                self.assertEqual(result["allow"], allowed)
                self.assertEqual(isinstance(result["text"], str), allowed)
