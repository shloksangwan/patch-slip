import unittest
from unittest.mock import patch

from proofpatch.logsearch import search_log
from proofpatch.retrieval import SIEError

SAMPLE = 'FAIL: test_bool_flag (Suite)\n  File "src/click/core.py", line 2, in get_default\nAssertionError: expected a boolean option'


class SearchTest(unittest.TestCase):
    def test_ranked_public_records(self):
        result = search_log(SAMPLE, top_k=2)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["hits"]), 2)
        self.assertTrue(all(hit["file"].startswith("src/click/") for hit in result["hits"]))
        self.assertTrue(all(len(hit["revision"]) == 40 for hit in result["hits"]))

    def test_out_of_scope_and_inference_error(self):
        with patch("proofpatch.logsearch.rank", side_effect=SIEError("unavailable")) as request:
            self.assertEqual(search_log(SAMPLE.replace("src/click", "src/finance"), mode="sie")["status"], "ask")
            request.assert_not_called()
            result = search_log(SAMPLE, mode="sie")
            self.assertEqual(result["status"], "abstain")
            self.assertFalse(result["hits"])
