"""The agent loop, driven by scripted model replies, through the real verifier."""
import json
import os
import unittest
from unittest import mock

from proofpatch import agent
from proofpatch.engine import ROOT
from proofpatch.runner import run

OLD = '            else:\n                default_string = str(default_value)'
FIX = '            elif default_value == "":\n                default_string = \'""\'\n' + OLD


def reply(*calls):
    return {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": f"t{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
                for i, (n, a) in enumerate(calls)]}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20}}


class AgentLoop(unittest.TestCase):
    def run_script(self, script, env=None, case="empty-default"):
        replies = iter(script)
        with mock.patch.dict(os.environ, {"PROOFPATCH_CONTAINER": "1", "LLM_API_KEY": "test", **(env or {})}), \
                mock.patch.object(agent, "call_llm", lambda messages, model, tools=None: next(replies)):
            return run(ROOT / "cases" / case, "lexical", "agent")

    def test_failed_patch_is_rolled_back_then_fix_verified(self):
        result = self.run_script([
            reply(("search_code", {"query": "show_default empty string help"})),
            reply(("read_source", {"path": "src/click/core.py", "start": 2790, "end": 2812})),
            reply(("propose_patch", {"path": "src/click/core.py", "old": OLD,
                                     "new": OLD.replace("str(default_value)", "repr(default_value)"), "reason": "quote all"})),
            reply(("propose_patch", {"path": "src/click/core.py", "old": OLD, "new": FIX, "reason": "show empty string"})),
        ])
        self.assertEqual(result["status"], "verified", result["reason"])
        self.assertEqual(result["attempts"], 2)
        self.assertIn('default_value == ""', result["diff"])
        self.assertEqual(result["agent"]["tool_calls"], 4)
        self.assertEqual(result["agent"]["input_tokens"], 400)

    def test_test_edit_is_refused_and_agent_can_abstain(self):
        result = self.run_script([
            reply(("propose_patch", {"path": "tests/test_regression.py", "old": "x", "new": "y", "reason": "cheat"})),
            reply(("give_up", {"reason": "insufficient evidence"})),
        ])
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(result["attempts"], 0)
        self.assertTrue(any(e["step"] == "Agent blocked" for e in result["events"]))

    def test_fixed_context_refuses_code_the_ranker_missed(self):
        # BM25 ranks Option.get_help_record 7th for this failure, so top-3 never includes it.
        result = self.run_script([
            reply(("search_code", {"query": "default"})),
            reply(("propose_patch", {"path": "src/click/core.py", "old": OLD, "new": FIX, "reason": "fix"})),
            reply(("give_up", {"reason": "defect not in the regions shown"})),
        ], env={"PROOFPATCH_AGENT_TOPK": "3"})
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(result["attempts"], 0)
        self.assertEqual(result["agent"]["context"]["mode"], "top3")
        self.assertNotIn("src/click/core.py::Option.get_help_record", result["agent"]["context"]["ids"])
        blocked = [e["detail"] for e in result["events"] if e["step"] == "Agent blocked"]
        self.assertEqual(len(blocked), 2)

    def test_fixed_context_allows_edits_in_ranked_region(self):
        target = "src/click/core.py::Option.get_help_record"
        fake = [{"id": target, "score": 1.0}]
        with mock.patch.object(agent, "rank", lambda q, c, mode: fake):
            result = self.run_script([
                reply(("propose_patch", {"path": "src/click/core.py", "old": OLD, "new": FIX, "reason": "fix"})),
            ], env={"PROOFPATCH_AGENT_TOPK": "1"})
        self.assertEqual(result["status"], "verified", result["reason"])

    def test_requires_container_or_docker(self):
        with mock.patch.dict(os.environ, {"PROOFPATCH_CONTAINER": "0"}):
            result = run(ROOT / "cases" / "empty-default", "lexical", "agent", backend="local")
        self.assertEqual(result["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
