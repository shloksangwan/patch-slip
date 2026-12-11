# Two-minute pitch (finals, December 20)

**Open on the hold (first 30 seconds).** In Click issue #1831 a user asked for less whitespace in command help. Our agent made the change, and all four tests for the request passed. Then Patch Slip ran an existing upstream test, and it failed: that test promises the exact blank line the user wanted removed. Patch Slip held the patch and put both expectations in front of a maintainer. A green test run alone could not have made that call.

**What Patch Slip is.** A repair agent for real Python regressions. An LLM plans: it searches the code (ranked by Superlinked SIE), reads source, compares history, and proposes a patch. Patch Slip proves: every patch runs against frozen tests, a compatibility suite and a checksum of the test files, in a disposable copy, and is rolled back unless it passes. A human approves anything that ships. The LLM proposes; Patch Slip proves.

**Five real Click bugs.** Three from the original build, plus two added because an earlier good version of the code never existed: #2500 (an empty-string default vanishes from help) and #2581 (shell completion names keep non-ASCII characters). Our earlier rule-based search could not fix those two: it tried 24 candidate edits on each and gave up. The agent fixed #2581 in every completed run, with the same one-line change Click's maintainers shipped.

**Numbers we measured** (free-tier Gemini 3.5 Flash Lite, pinned, 3 repeats × 5 cases × 2 retrieval modes, two rounds):

- 44 of 51 completed runs reached the correct decision: verified fix, or hold on the conflicting patch.
- The other 7 gave up and said so. No run produced a wrong verdict. No edit to a test file was ever accepted.
- Per case: boolean option 11/11, path diagnostic 11/11, completion name 12/12, wrapped help held 6/6, empty default 4/11. With stronger free models, empty default was fixed 2 of 2 times.
- 9 further runs could not start because the free tier's daily quota ran out. We report them as not run, not as failures.

**Where SIE fits, honestly.**

- Retrieval: on 16 held-out diagnostic questions, the SIE reranker put the right function first 7 times vs 5 for keyword search, at about 280 ms vs 25 ms.
- Extraction: SIE's Qwen3.5-4B pulls the failing test, frame and exception out of a pasted CI log, and every field is tied to the log line it came from.
- Guard: SIE's Qwen3Guard checks every reviewer message before release. It passed real English and Hindi summaries and blocked an injected "run rm -rf /" message.
- At the repair level, SIE context and keyword context reached the same success rate (22/25 vs 22/26). We do not claim SIE saved tokens: in our runs the difference was within noise.

**Close.** Patch Slip is useful because it can say no. It fixes what it can prove, holds what conflicts, and gives up when it does not know.

## Five questions judges may ask

**Is the LLM just reverting code?** No. The two newest cases have no earlier good version to revert to. The rule-based search gave up on both; the agent wrote new code. [Agent](../proofpatch/agent.py) · [Results](../evaluation/agent-compare-v1-ids-only.json), [round 2](../evaluation/agent-compare-v2-code-previews.json)

**Why a free model?** To show the verifier, not the model, carries the trust. Any OpenAI-compatible model can be plugged in with `LLM_MODEL` and `LLM_BASE_URL`. A stronger model should lift the empty-default rate; the safety numbers do not depend on it.

**How do you stop the agent cheating?** Writes are limited to existing `src/*.py` files. Test files are hashed before and after every trial. The agent's attempt to edit a test is refused and logged. Generated code runs in Docker or an isolated container with no access to the controller. [Policy](../proofpatch/engine.py) · [Agent tests](../tests/test_agent.py)

**What did SIE actually change?** Ranking quality on held-out questions, grounded extraction of CI logs, and a guard on outgoing messages. Repair success was equal with or without SIE ranking on these five cases.

**What would you do with more time?** Run the agent on other repositories' CI histories, and test whether SIE embeddings plus the reranker beat keyword search before the shortlist, where the reranker cannot help today.
