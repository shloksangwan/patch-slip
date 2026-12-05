# Localizing code from a diagnostic description

The evaluation asks whether a maintainer would see the relevant Click function among the first three results. It uses 24 manually written descriptions of features drawn from three pinned Click revisions. Every description is paired with its intended symbol. Eight descriptions from four feature groups form the development split. Sixteen from eight other feature groups form the test split. The fixture descriptions and labels were written before the measured run.

The corpus contains 1,287 versioned source regions. Matching qualified symbols with identical source collapse to one entry, leaving 890 entries from 487 unique symbols. Each record keeps a source revision. A changed function may appear more than once. A hit is the first result matching the labeled symbol at any revision. This evaluates finding a function, independent of choosing an exact historical revision. The candidate pool is the same for both methods, and SIE only changes the ordering of the twelve BM25 candidates.

## Reproduce

Launch the [local SIE reranker](../evaluation/sie.md) and run in the project root:

```sh
export SIE_BASE_URL=http://127.0.0.1:18971
export SIE_RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
python3 -B eval/benchmark.py --out eval/metrics.json
```

The JSON records each rank and elapsed time, the index-build duration, per-query shortlist generation and HTTP round-trip time, and the model ID. Hosted billing data was unavailable. The local CPU measurements do not establish a hosted dollar cost. Hit@1 and Hit@3 are fractions of queries with the labeled symbol in that prefix. MRR@12 averages the reciprocal of its first rank, with zero for misses.

In the held-out split, SIE placed the target first for seven of sixteen queries and in the top three for nine. BM25 placed it first for five and in the top three for seven. The development split yielded three of eight top-three hits for each method. The small, authored benchmark covers one project. Consult [metrics.json](metrics.json) for rank lists and observed timing and [the historical repair report](../evidence/index.html) for independently checked code changes.
