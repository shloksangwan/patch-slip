Workflow: A Python maintainer reproduces a reported regression, inspects the changed code and decides whether a fix preserves existing behavior.  
Input: A failing test, the affected Python package at a pinned Git revision and an earlier revision selected by the maintainer.  
Action: Patch Slip ranks candidate functions, proposes a small patch and runs it in a temporary checkout for review.  
Proof: The review record shows the tests and actions actually observed, including the original failure, the proposed diff when available and any conflicting compatibility check.

# Patch Slip

**Can a patch fix the reported bug and still be wrong to ship?** In Click issue #1831, a developer wanted an unwanted blank line removed from command help. Patch Slip repairs the output. Four focused checks turn green. An existing upstream test then fails because it explicitly requires that blank line. Patch Slip holds the change and shows the maintainer both expectations.

## Finals update 2: the missing test, written first

A semifinal judge pointed out that teams already run a fixed test suite in CI. True, and when a user reports a bug, that suite was green. Patch Slip now starts there.

- **Test first.** With the existing suite green, the agent turns the issue text into one new test. The controller accepts it only if it fails on today's code by an assertion, or by a crash inside the library, while every existing test still passes. Then it is frozen and checksummed, and only then does the repair agent run. The reviewer approves the test and the fix under one hash, and the pull request ships both. Try *Write test first* on a bundled case in the [live app](https://proofpatch-review.onrender.com).
- **Head-to-head on 12 real Click bugs.** [harvest_cases.py](evaluation/harvest_cases.py) built them from Click's history with no model: the parent commit's source and full suite (green), the issue from GitHub, and the maintainers' own regression test held back for scoring. The same free model (gemini-3.5-flash-lite) and tools ran each issue twice: as a self-graded agent that writes its own test and fix and decides when it is done, and inside Patch Slip. [head_to_head.py](evaluation/head_to_head.py)

| Outcome on 12 bugs | Patch Slip, test first | Self-graded agent |
|---|---|---|
| Correct fix | 5 | 3 |
| **Wrong fix shipped** | **0** | **2** |
| Held for a human | 7 | 7 |

Patch Slip's frozen test also passed against the maintainers' own fix in 8 of 10 cases, so it asked for the behavior they chose. [Results](evaluation/head-to-head-v1/summary.json)

- **Hardening.** On the hosted demo, code the agent writes cannot read the controller's API keys: the controller marks itself non-dumpable on Linux, and a test proves the difference. Timed-out sandbox containers are now removed. pytest is upgraded to 9.0.3 (pip-audit clean).

## Finals update: a live repair agent

The original submission is tagged [`submission-2026-12-07`](https://github.com/shloksangwan/patch-slip/tree/submission-2026-12-07). Since then:

- **An LLM proposes, Patch Slip proves.** A tool-calling agent (free Gemini Flash tier, any OpenAI-compatible model) searches the code with SIE, reads source and proposes a patch. Every proposal runs through the same frozen-test verifier. The agent can also give up, which is how it abstains. Model-written code only runs inside a container.
- **Break it.** Pick one of 40 vetted one-line bugs and plant it live in Click. Click's own 590-test pytest suite catches it. The agent is told only that tests fail, not where.
- **Approval opens a real pull request**, on our fork of Click only (upstream is refused in code). The planted bug is its own commit, so the PR shows only the repair, with the failing tests before and the patch. One PR per patch hash, at most 20 a day. Example: [shloksangwan/click#2](https://github.com/shloksangwan/click/pull/2).
- **SIE in three places:** Qwen3-Reranker ranks code, Qwen3.5-4B extracts the failing test, exception and frame from a raw CI log with a cited line for each, and Qwen3Guard checks every outgoing message (English and Hindi).
- **Two more real Click bugs** with no earlier good version to roll back to: [#2500](https://github.com/pallets/click/issues/2500) and [#2581](https://github.com/pallets/click/issues/2581).

**Measured** (gemini-3.5-flash-lite pinned, two rounds, 51 completed agent runs): 44 reached the right decision and 7 gave up and said so. **0 wrong verdicts, 0 test edits accepted.** Per case: #1925 11/11 verified, #2236 11/11, #2581 12/12, #1831 6/6 held (correct), #2500 4/11 verified and the rest abstained. With the agent free to search, repair success was the same with SIE or BM25 ranking (22/25 vs 22/26); SIE's gain shows in ranking (7 of 16 held-out queries first, vs 5). [Raw results](evaluation/agent-compare-v2-code-previews.json) · [Finals pitch](docs/pitch.md)

[View the finals deck](demo/patch-slip-finals.pdf) ([PowerPoint](demo/patch-slip-finals.pptx)) or the [original five-slide deck](demo/patch-slip.pdf).

**Try it online:** [live Command Center](https://proofpatch-review.onrender.com) (click *Run judge demo*; free host, first load can take about a minute to wake) · [recorded evidence report](https://shloksangwan.github.io/patch-slip/) (static, always available).

Watch the [one-minute narrated evidence walkthrough](demo/walkthrough.mp4), or follow the [live demo notes](DEMO.md).

[Open the interactive evidence report](evidence/index.html) after downloading the project. It runs offline in a browser. Select a case, switch between SIE and the baseline, expand the test output, and download a diff. On GitHub, the same results are available in [JSON](evidence/evidence.json) and the [upstream test audit](evaluation/upstream.md).

Start the interactive workspace using `docker compose up --build`, then open [localhost:8080](http://localhost:8080). The default starts a local review workspace, serves saved SIE evidence and can execute a fresh BM25 repair on a bundled case. Use the optional SIE configuration for fresh inference. [Deployment guide](docs/deployment.md) · [Three-minute demo](DEMO.md) · [Pitch and five judge questions](docs/pitch.md) · [Requirements and file index](docs/requirements.md)

![Patch Slip holding a live SIE patch after four focused checks pass and the historical Click suite finds one failure](demo/command-center.png)

[Live verification receipt](evaluation/command-center-live.json) · [Complete repository file tree](docs/tree.txt)

## What the maintainer reviews

```mermaid
flowchart TD
    A["Failing test + pinned source + earlier revision"] --> B["Reproduce failure in a temporary checkout"]
    B --> C["BM25 shortlist of candidate functions"]
    C --> D["SIE reranks the shortlist"]
    D --> E["Propose a source edit from earlier behavior"]
    E --> F{"Same focused tests pass?"}
    F -->|No, trials remain| E
    F -->|No, budget exhausted| G["Abstain and record trials"]
    F -->|Yes| H{"Compatibility checks pass?"}
    H -->|Conflict| I["Hold patch and show both expectations"]
    H -->|Yes| J["Present patch and evidence for approval"]
```

JetBrains Air's Fix Failed CI automation also diagnoses build failures, checks proposed repairs and can open a pull request. Patch Slip specializes in a maintainer's review of reproducible Python regressions. Its evidence pairs two pinned source versions, the failing and preserved test contracts, and a historical test-suite result matched to the patch by hash. [Competitor comparison and source](docs/competition.md)

## Three cases from a real repository

Each case contains the complete Click Python package at two pinned revisions. The focused tests reproduce documented bugs or behavior requests from Click's history. The failure logs are produced locally. The later maintainer fixes supply evaluation labels only. The repair search receives the failing test output, the broken source and its earlier history.

| Case | User-visible effect | Full historical suite after patch | Decision |
|---|---|---|---|
| [Boolean option metadata](https://github.com/pallets/click/issues/1925) | A tool that inspects CLI options mistakes a value-taking Boolean option for a switch | 486 passed | Patch available for approval |
| [Path permission error](https://github.com/pallets/click/pull/2236) | A user denied read access is told the file needs execute permission | 573 passed | Patch available for approval |
| [Wrapped help](https://github.com/pallets/click/issues/1831) | Narrow terminal output inserts a blank line between options | 268 passed, 1 failed | Held for a behavior decision |

All three proposed patches passed their four focused regression checks. Every full-suite invocation also reported 21 skipped tests and one expected failure. These numbers are executions on different revisions of the same project. [Independent audit, logs and patch hashes](evaluation/upstream.md)

## Try it

Use Python 3.11 or 3.12 and install the project dependencies with `python3 -m pip install -r requirements.txt`. For an isolated environment, use the steps in the deployment guide. From the directory containing this README, this offline command reproduces the permission bug, searches history, verifies the repair, and writes a new HTML report.

```sh
python3 -B -m proofpatch --case path-diagnostic --ranker lexical --out runs/first-repair
```

For the hackathon demo, use a running SIE instance or SIE Serverless. The included comparison was measured with an actual local SIE server and a CPU reranker. Reproduce it with the model and instructions in the [SIE benchmark guide](evaluation/sie.md). Once the endpoint is configured, run both rankers together.

```sh
python3 -B -m proofpatch --ranker compare --out runs/comparison
```

Open `runs/comparison/index.html`. The CLI returns **0** when every candidate passes verification, **2** when an otherwise completed run needs human review, and **1** when a run fails, is blocked, or finds no verified repair. The three-case comparison is expected to return **2**.

## How a decision is made

1. **Reproduce the failure.** Run the frozen regression tests on the broken source. Run the separate compatibility test on that same source to establish that it originally passed.
2. **Locate the code.** Split the package into named Python functions. BM25 searches those functions using the failure log. SIE scores the same shortlist of up to 12 functions to determine inspection order. The report includes the model, ranked functions, scores, and retrieval time.
3. **Try a bounded repair.** Compare each selected function with its earlier implementation. The history strategy can recover a guard, restore a diagnostic literal under the same branch condition, or reverse a small set of source changes. Each rejected trial is discarded. Search stops at the configured budget.
4. **Check the result.** Rerun the frozen regression suite, verify its test count and checksum, then run the original compatibility check. A behavioral conflict holds the patch for a person. The published report also joins an independent full-suite result only when the case, source revision and patch hash match.
5. **Present the evidence.** A reviewer can inspect and download the patch. Applying it to a shared branch is a separate human action.

The local SIE and BM25 runs both found a targeted repair in all three cases. The chosen general-purpose SIE model ranked the upstream-edited function lower on two cases and tied on the third. We also measured retrieval on 16 held-out authored Click diagnostics: the labeled function ranked first on 5/16 with BM25 and 7/16 with SIE, with median retrieval times of 24 ms and 282 ms. These are retrieval queries in one project; they do not represent 16 additional repairs. [Labels, split, latency and per-query results](eval/metrics.json). [Model, method and results](evaluation/sie.md)

## Try another Python project

Use a dependency-free Python package and a directory of reproducible stdlib `unittest` cases. Select a commit with the failure and a strict ancestor likely to contain useful prior behavior. The importer reads Git objects without checking out or changing the repository. Custom projects execute inside Docker. Install Docker and fetch the verification image once.

```sh
docker pull python:3.11-slim
python3 -B -m proofpatch --repo /path/to/repository \
  --package src/example --base BROKEN_COMMIT_HASH --previous EARLIER_COMMIT_HASH \
  --tests /path/to/regression-tests --ranker sie --out runs/custom
```

We exercised this entry point on a local Click clone with Docker and the lexical ranker. It reproduced the Boolean option failure and verified the repair against the four supplied tests. [Custom Git run](evaluation/custom-docker.json)

The package importer reads Python source under the selected package directory. Projects requiring third-party packages, compiled extensions, external services or non-Python package data need a suitable verifier before use. The report's patch paths start at `src/`; check their mapping before applying a diff to another repository layout. New cases without a compatibility suite or a matching upstream audit report only the checks actually executed.

## Tool permissions

| Allowed | Boundary |
|---|---|
| Read pinned package source, earlier source and test output | Retrieval does not receive later fixes or evaluation labels. Hosted SIE receives the query and candidate snippets. Use self-hosted SIE for local processing. |
| Edit an existing Python file under `src/` | The controller validates the destination and blocks edits to tests, paths outside the tree and symlink escapes. Each audit records a deliberate probe that tries to select a test file for editing and is rejected. |
| Run a fixed unittest command | Trusted bundled history cases can use the local interpreter. Imported projects and generated patches use Docker with networking disabled, read-only mounts, dropped capabilities and CPU, process and memory limits. |
| Produce evidence for approval | The controller writes reports and exposes the diff for review. After a human approves, it can open one pull request on the configured fork (`PROOFPATCH_PR_REPO`), never on the upstream project. It has no merge, push-to-default-branch or deployment action. |

The optional `--strategy model` requests one edit from a SIE generation model. Set `SIE_REPAIR_MODEL` to a model your endpoint serves and pull the Docker image first. Its proposal format has automated tests. The original submission's results use the history strategy; the finals numbers above use the `--strategy agent` path. Cases were selected from Click's history, and performance on arbitrary CI failures remains unmeasured.

The [model inventory](docs/models.md) distinguishes measured local inference, hosted alternatives, optional intake and message checks, and the generation path.

## Verification and licensing

```sh
python3 -B -m unittest discover -s tests -v
```

[Patch Slip source](proofpatch/) is MIT licensed. Click package snapshots, historical sources and adapted tests retain their upstream BSD-3-Clause notices. Each case includes its original license and Git provenance.

Superlinked has permission to republish this project as an example.
