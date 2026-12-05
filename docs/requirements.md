# Judge's evidence index

| Track 2 requirement | What the judge can inspect |
|---|---|
| Real engineering work and real history | Three pinned Click revisions with public issue or PR links, full historical Python packages, and locally reproduced failure logs. [Case definitions](../cases/) · [Original suite audit](../evaluation/upstream.md) |
| Meaningful SIE use | A real local inference server reranked query and source pairs before patch search. Its scores and function order are in six comparative runs. [Model and benchmark](../evaluation/sie.md) · [Run records](../evidence/evidence.json) |
| Perform work through tools | The controller reads Git snapshots, edits permitted source files, runs tests, and captures a unified diff. The web service accepts local approval for eligible patches and preserves its review receipt. [Runner](../proofpatch/runner.py) · [Decision handling](../proofpatch/jobs.py) |
| Verify each outcome | All three patches pass their four focused tests. Two pass their original suites and a third fails a conflicting historical assertion. Frozen tests, output, and patch hashes are inspectable. [Per-case output](../evidence/index.html) · [Full-suite results](../evaluation/upstream-checks/results.json) |
| Protect systems and retain an audit | The source-write policy blocks a deliberate attempt to select a test file. Imported code runs in Docker. Approving an eligible live result applies it to an isolated local copy. Shared repositories remain under human control. [Source policy](../proofpatch/engine.py) · [Decisions](../proofpatch/decisions.py) |
| Three end-to-end cases | Demonstrate the unreadable file, Boolean option and wrapped help cases in the review workspace; select the same cases in the portable evidence report when offline. [Three-minute script](../DEMO.md) |
| Measured number | In the published historical replay, both modes needed 1, 4 and 1 trial. On 16 separate held-out authored diagnostics, BM25 placed the target first 5 times, SIE 7 times. The median was 24 ms versus 282 ms. All 24 labels, split memberships and individual results are available. [Retrieval evaluation](../eval/metrics.json) |
| Block one unsafe action or abstain | The public demo includes the policy probe, the actual blocked compatibility release and all checks that caused that release decision. [Recorded evidence](../evidence/index.html) |
| README and license | The first four README lines describe workflow, input, action and proof. The repository includes MIT terms for Patch Slip, each historical Click license, and the requested permission sentence. [README](../README.md) · [MIT license](../LICENSE) |
| Public repository and formal submission | The package can be published and submitted by the team. A local ZIP or localhost demo by itself does not satisfy the organizer's public repository requirement. Check the final public URL and submit it by the organizer's deadline. |

The final [live HTTP acceptance receipt](../evaluation/command-center-live.json) includes 56 streamed events, three real SIE scores and three outcomes. The [acceptance driver](../evaluation/check_command_center.py) also checks hash mismatches, repeated approvals, cross-session isolation, and the veto on the held patch.

## Project file tree

The tree lists the files used for the demonstration. Repeated Click source packages and their neighboring compatibility tests are grouped to keep the index readable.

```text
Patch Slip/
├── README.md                  Four-line overview, architecture and quick start
├── DEMO.md                    Three-minute script with screen cues
├── LICENSE                    MIT terms for Patch Slip
├── Dockerfile · compose.yaml · render.yaml · requirements.txt · .env.example
├── .github/workflows/verify.yml
├── proofpatch/
│   ├── server.py · jobs.py · decisions.py · schemas.py   HTTP API, persistent runs and release policy
│   ├── intake.py · retrieval.py · model.py      Parse, rank and optionally generate
│   ├── runner.py · engine.py · history.py       Repair loop, permitted tools, search
│   └── gitinput.py · report.py · __main__.py    Git import, portable report and CLI
├── web/                        index.html · app.js · style.css
├── cases/
│   ├── boolean-option/
│   ├── path-diagnostic/
│   └── wrapped-help/           Each contains case.json, src/, tests/, compatibility/, license
├── evidence/                   index.html · evidence.json
├── demo/                       walkthrough.mp4
├── eval/                       benchmark.py · labels.json · metrics.json
├── evaluation/
│   ├── history/                Complete earlier package for each case
│   ├── check_upstream.py · upstream.md · upstream-checks/
│   └── custom-docker.json · sie.md
├── docs/                       requirements.md · deployment.md · models.md · competition.md · pitch.md
└── tests/                      Checks on project behavior and policy
```
