# Independent upstream test results

Two repairs passed the complete test suites from their Click revisions. The third repaired the reported help layout and broke an existing expectation. A maintainer needs to decide which behavior the project intends before that patch can ship.

| Click case | Original upstream suite | Suite with Patch Slip diff | Review decision |
| --- | ---: | ---: | --- |
| [Boolean option metadata](https://github.com/pallets/click/issues/1925) | 486 passed | 486 passed | Focused regression fixed, original suite green |
| [Path permission message](https://github.com/pallets/click/pull/2236) | 573 passed | 573 passed | Focused regression fixed, original suite green |
| [Wrapped help output](https://github.com/pallets/click/issues/1831) | 269 passed | 268 passed, 1 failed | Hold for maintainer review |

Each run also reported 21 skips and 1 expected failure. The table counts test executions on separate historical revisions. Revisions share many tests. It would be misleading to add them together as a count of unique tests.

The failing help test asserts that a long option description ends in a blank row. The regression case asserts that the next option follows immediately. Both tests used a narrow terminal. The proposed patch removed the blank row, so it cannot satisfy both assertions. The later upstream fix removed the conflicting test at the same time it changed the formatter. Patch Slip preserved that test and recorded its failure. [Upstream fix and test change](https://github.com/pallets/click/commit/bc21607df91d6c18f8c1054b82a59127cd17f0ea)

## Reproduce the comparison

The bundled run used CPython 3.9.6, pytest 6.2.5, and macOS on Apple Silicon. From the project root with a local clone of pallets/click and pytest 6.2.5 installed, run:

```sh
python evaluation/check_upstream.py /path/to/click evidence/evidence.json --out audit
```

If the evidence file is in a different run directory, substitute its path. The checker extracts the original test suite and its support files from each pinned revision and applies the emitted diff in a separate temporary directory. It executes the entire suite before and after, writes both logs, and returns a nonzero status if any suite has an unexpected failure. For the bundled patches the expected process status is 1. The independent comparison runs offline once the local clone and pytest are available.

The case tests are local reproductions of real GitHub reports. The before-and-after results come from executing them here. They do not imply a particular historical GitHub Actions job failed. [Full logs and patch digests](upstream-checks/results.json)
