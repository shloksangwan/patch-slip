# Two-minute pitch

A maintainer gets a failing test. The bug might be one line. The expensive decision is whether changing that line breaks a promise elsewhere. We built Patch Slip for that decision.

Take Click, a real Python library. When a command couldn't read a file, it told the user the file wasn't executable. A maintainer could see the mistake immediately. Finding the right branch, preserving the actual execute-permission error, and verifying the change took more work. Patch Slip reproduces the original failure, ranks candidate functions with SIE, searches an earlier revision, and tests each edit. Its successful diff changes the read error. All four focused checks pass. In our independent replay, 573 upstream tests pass too.

A second case shows why a green test can't decide whether to ship. The user wanted less whitespace in the command help. Removing one blank row satisfied all four focused tests. But an existing upstream assertion explicitly promised that row. Patch Slip held the patch. A maintainer could see both expectations and choose whose behavior to change.

We measured three cases from real project history. Two candidate patches passed their original upstream suites. We also measured SIE against a lexical baseline. Both reached the same decisions, and the general-purpose reranker placed the target function lower twice. In a separate test on sixteen held-out diagnostic questions, SIE ranked the correct function first seven times, versus five for lexical search. These are retrieval results; the three historical regressions are our repair evidence.

Our deliverable is a review record a developer can examine and reproduce. It contains the failure, the attempted edits, the test results, and the exact patch a human is being asked to approve.

## Five questions judges may ask

**How do we know you didn't hardcode Click's repairs?** The historical search reads a supplied ancestor, compares source structures and tries candidates. It does not receive the later repair or symbol label. The operator set is deliberately narrow and the cases were selected for it. Inspect the search code, run it on a local Git repository, or change a test and observe the outcome. [Search implementation](../proofpatch/history.py) · [Custom Git verification](../evaluation/custom-docker.json)

**What did SIE contribute if BM25 sometimes ranked better?** BM25 selected up to 12 functions. The local SIE model scored the same shortlist and controlled the search order. The measured trials and repairs were equal for both rankers, and SIE ranked the target lower twice. On a separate set of 16 held-out authored questions the top-one result was 7/16 versus 5/16, at a median latency of 264 milliseconds versus 29. Neither small sample establishes performance across other repositories. [Individual held-out results](../eval/metrics.json). [Measurement](../evaluation/sie.md)

**How did you stop the agent from deleting the failing test?** The controller restricts writes to existing Python source under the case's source directory. It hashes the test files and checks their identity and test counts again after execution. It demonstrates the restriction with a deliberate blocked edit. Custom code and generated candidates use Docker. Test execution remains evidence of the observed behavior, not a formal proof of all possible behavior. [Tool policy and verification](../proofpatch/engine.py)

**Did all three full suites pass?** Two did. The help patch adds one failure to a historical suite that passed before the edit. Its assertion directly contradicts the requested layout. Both retrieval modes held that patch for review. The later upstream fix changed the intended contract too. [Logs and upstream fix](../evaluation/upstream.md)

**What can another team run on a new project?** Supply a local Git checkout, a failing revision, a strict ancestor, a dependency-free Python package and a frozen unittest suite. The CLI imports both source trees and runs the tests inside Docker. The published evidence covers a real Click clone. Projects requiring a database, compiled extension or bespoke build need a corresponding verifier. [Custom project instructions](../README.md#try-another-python-project)
