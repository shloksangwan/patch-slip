# Closest existing product

JetBrains Air’s **Fix Failed CI** automation is the closest documented product we found. A failed workflow starts an investigation. The agent reads logs and source, runs tests, and can open a pull request or report why a fix would be unsafe. It already addresses weakened assertions and disabled tests. [JetBrains Air documentation](https://www.jetbrains.com/help/air/fix-failed-ci-automatically.html)

Patch Slip gives a maintainer a reproducible experiment on two pinned revisions. It runs a targeted regression and an independently preserved compatibility check, records their outcomes against the same candidate, and can attach the original suite result by patch hash. On Click’s wrapped-help case, the proposed behavior passes all four focused tests while an old, still-valid expectation fails. The reviewer sees the conflicting output assertions and the exact patch. [Evidence report](../evidence/index.html) · [Independent upstream audit](../evaluation/upstream.md)

Our claim is specific to what this project demonstrates. The published comparison does not measure either product's overall repair accuracy, infer features Air could never support, or establish an industry first.
