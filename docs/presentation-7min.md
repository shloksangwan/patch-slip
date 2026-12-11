# Patch Slip: 7-minute presentation

Open before you start: the live site (https://proofpatch-review.onrender.com, opened 2 minutes early so it is awake), the fork's pull requests (https://github.com/shloksangwan/click/pulls), and `docs/pitch.md` for numbers.

## 0:00 to 0:45 · The problem

"A failing test is the easy part. The hard part is deciding whether a fix is safe to ship. A patch can turn your red test green and quietly break a promise somewhere else. Patch Slip is a repair agent that has to prove its patch before a human ever sees an Approve button."

## 0:45 to 1:45 · The hold (Click issue #1831)

Show the wrapped-help case in the inbox.

"A Click user asked for less whitespace in help output. Our agent made the change and all four tests for the request passed. Then Patch Slip ran an existing upstream test, and it failed, because that test promises the blank line the user wanted removed. Patch Slip held the patch and showed the maintainer both expectations. A green test alone would have shipped a regression."

## 1:45 to 4:15 · Live: Break it

Click **Break it**, let a judge pick a bug (or **Pick at random**), click **Plant bug and repair**.

While it runs (about 1 to 2 minutes), narrate the trace:

- "That one-line bug now fails Click's own 590-test suite. The agent is told only that tests fail, not where."
- "SIE ranks the code most related to the failure. The agent reads, plans, and proposes a patch."
- "Every patch runs against the frozen tests in a disposable copy. The test files are checksummed, so the agent cannot edit them to cheat. If tests fail, the patch is rolled back."

When it is verified, open **Approvals** and approve. Then open the pull request link.

"Approval opens a real pull request in our fork of Click. The PR contains only the one-line repair, with the before and after test results and the audit hashes."

**Fallback** (free model rate limit or slow wake-up): say so plainly, then show the recorded PR at https://github.com/shloksangwan/click/pull/1 and the evidence report. Do not wait on a stuck screen.

## 4:15 to 5:30 · Numbers

"We measured, and we report what we got."

- Five real Click bugs. Two of them (#2500, #2581) never had a good version to roll back to. Our older rule-based search gave up on both; the agent wrote new fixes.
- 44 of 51 completed agent runs reached the right decision. The other 7 gave up and said so. Zero wrong verdicts. Zero test edits accepted.
- SIE in three places, all live: reranking code (right function first 7 of 16 held-out questions vs 5 for keyword search), extracting the failing test and exception from a CI log with line citations, and guarding outgoing messages (it blocked an injected `rm -rf /`).
- Honest result: with free search, repair success was the same with or without SIE ranking. [Add the fixed-context result here if it has been run.]

## 5:30 to 6:30 · Why this is different

"Most coding agents are judged by how often they say 'fixed'. Patch Slip is useful because it can say no: it fixes what it can prove, holds what conflicts, and gives up when it does not know. The model is replaceable. We ran this on a free model on purpose: the trust comes from the verifier, not the model."

## 6:30 to 7:00 · Close

"Real repository, real bugs, real tests, a real pull request, and a human approves every change. Thank you. Happy to plant another bug if you want to pick one."

## Likely questions (short answers)

- **Is it just reverting?** No. Two cases had nothing to revert to, and Break-it bugs are planted live.
- **Why a free model?** To show the safety does not depend on the model. Any OpenAI-compatible model plugs in.
- **Can it open PRs on Click itself?** No. It refuses the upstream repository and only opens PRs in our fork, after a human approves the exact patch hash, with a daily cap.
- **What did SIE change?** Retrieval quality, grounded log extraction and the guard. At repair level, equal success on these cases; we say so.
