# Patch Slip: 7-minute live demo (no slides)

Scored on: problem, solution, technical innovation, presentation, demo, Superlinked integration.

**Before the call (10 min early):** open https://proofpatch-review.onrender.com to wake it. Keep two tabs: the site, and https://github.com/shloksangwan/click/pull/1 (fallback). Share your whole screen in Google Meet. Do not run Break-it during practice after 1:30 PM IST more than once (free model quota).

## 0:00 to 0:40 · Problem (inbox open)

"A failing test is the easy part. The hard part is knowing whether a fix is safe to ship. A patch can turn a red test green and quietly break a promise somewhere else. Patch Slip is a repair agent that has to prove its patch before a human ever sees Approve. These are real bugs from Click, a Python library millions of developers use."

## 0:40 to 1:10 · Start Break it (it runs while you talk)

Click **Break it** → pick **Option.add_to_parser · swaps and/or** (or Pick at random) → **Plant bug and repair**.

"I just planted a one-line bug in Click. Click's own 590 tests catch it. The agent is only told that tests fail, not where. It will run while I show you the rest."

## 1:10 to 2:30 · The hold: why we built this (click issue #1831 in the queue)

Point at: failure log, **Decision: Hold for review**, **Upstream tests: 269 → 268 passed, 1 failed**.

"Real Click issue: a user wanted less whitespace in help. The fix passed all four tests for that request. Then Patch Slip ran Click's existing suite and one test failed, because it promises the exact blank line the user wanted removed. So it held the patch and shows both expectations. An agent that stops at green would have shipped a regression."

## 2:30 to 3:30 · Superlinked SIE (open Metrics, then Analyze a CI log)

Metrics: "SIE's Qwen3 reranker ranks the code. It put the right function first 7 of 16 held-out questions, against 5 for keyword search."

**Analyze a CI log** → Source format **PR check JSON** → **Use sample log** → mode SIE → **Analyze log** (the plain-log sample has three failures, so SIE correctly asks you to pick one): "SIE's Qwen3.5 pulls the failing test, frame and exception out of a raw log, and cites the line for each. And SIE's Qwen3Guard checks every message before it leaves; it blocked an injected rm -rf."

## 3:30 to 5:30 · Back to Break it (select the planted case)

Walk the trace top to bottom: Reproduced (590 tests) → SIE ranking → Agent search / read → Proposed patch → Trial → Regression suite passed.

"The LLM proposes, Patch Slip proves. Every patch runs against the frozen tests in a disposable copy. Test files are checksummed, so the agent can't edit them to cheat. Failed patches are rolled back. It only gets a green light when the full suite passes."

Open **Approvals** → **Approve** → click the pull request link.

"Approval opens a real pull request in our fork of Click. It contains only the one-line repair, with before and after test results and audit hashes in the description. It never opens PRs on the real Click repo."

**If the run stalled (free model limit):** "The free model hit its rate limit, so here's the same flow recorded earlier," and open the PR tab.

## 5:30 to 6:30 · Numbers

"We measured: 44 of 51 agent runs reached the right decision; the other 7 gave up and said so. Zero wrong verdicts, zero test edits accepted. Two of the bugs never had a good version to roll back to, and the agent still fixed them. All on a free model, to show the trust comes from the verifier, not the model."

## 6:30 to 7:00 · Close

"Patch Slip is useful because it can say no: it fixes what it can prove, holds what conflicts, and gives up when it doesn't know. Thank you."

## If asked

- **Just reverting?** No: two bugs had nothing to revert to, and Break-it bugs are planted live.
- **Why free model?** Safety doesn't depend on the model. Any tool-calling model plugs in.
- **What does SIE change?** Ranking, grounded log extraction and the guard. With free search, repair success was equal with or without SIE ranking; we say so.
