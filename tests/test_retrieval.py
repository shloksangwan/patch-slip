"""Regression checks for which code SIE ranks and which edits the model can return."""

import json
import unittest
from unittest.mock import patch

from proofpatch import model, retrieval


class TestRetrieval(unittest.TestCase):
    def test_both_modes_share_a_shortlist_and_scores_follow_ids(self):
        docs = {f"mod{i}": f"option count {i}" for i in range(20)}
        baseline = retrieval.rank("option count 0", docs)
        self.assertEqual(baseline[0]["id"], "mod0")
        self.assertEqual(len(baseline), retrieval.SHORTLIST_SIZE)

        def respond(route, request):
            items = request["items"]
            self.assertEqual([i["id"] for i in items], [i["id"] for i in baseline])
            return {"scores": [{"item_id": i["id"], "score": j} for j, i in enumerate(items)]}

        with patch.object(retrieval, "post_json", side_effect=respond):
            ranked = retrieval.rank("option count 0", docs, "sie")
        self.assertEqual(ranked[0]["id"], baseline[-1]["id"])

    def test_invalid_scores_never_turn_into_a_lexical_success(self):
        for hits in ([], [{"item_id": "a", "score": float("nan")}],
                     [{"item_id": "b", "score": 1}], [{"item_id": "a", "score": 1}] * 2):
            with self.subTest(hits=hits), patch.object(retrieval, "post_json", return_value={"scores": hits}):
                with self.assertRaises(retrieval.SIEError):
                    retrieval.rank("f", {"a": "foo"}, "sie")

    @patch.dict("os.environ", {"SIE_REPAIR_MODEL": "test-model"})
    def test_only_unique_in_context_edits_are_returned(self):
        source = {"main.py": "one()\ntwo()\ntwo()"}
        edit = {"path": "main.py", "old": "one()", "new": "three()", "reason": "Handles the missing case"}
        for value, good in [(edit, True), ({**edit, "old": "two()"}, False),
                            ({**edit, "path": "test_a.py"}, False), ({"abstain": True}, False)]:
            response = {"choices": [{"message": {"content": json.dumps(value)}}]}
            with self.subTest(value=value), patch.object(model, "post_json", return_value=response):
                if good:
                    self.assertEqual(model.propose("failure", source), edit)
                else:
                    with self.assertRaises(retrieval.SIEError):
                        model.propose("failure", source)
