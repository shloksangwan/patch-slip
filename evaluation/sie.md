# Reproduce the SIE benchmark

The six recorded runs replay three Click regressions using the history repair strategy. Each mode receives the same failing test log and up to 12 candidate functions from a BM25 search. In SIE mode, a model scores query and source pairs. Its scores determine the order in which Patch Slip inspects candidates. The two modes use the same edit operators, trial budget, and test command.

## Run locally

The measured run used Python 3.12 for SIE, sie-server 0.11.4 and the CPU backend on an Apple M5. The tested model was `cross-encoder/ms-marco-MiniLM-L-6-v2` at revision `c5ee24cb16019beea0893ab7796b1df96625c6b8`. On macOS with uv installed, start the server in a terminal. The initial startup downloads model weights.

```sh
uv venv --python 3.12 .venv-sie
uv pip install --python .venv-sie/bin/python 'sie-server[local]==0.11.4'
export SIE_RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
.venv-sie/bin/sie-server serve --host 127.0.0.1 --port 18971 --device cpu \
    --no-remote-serving --models "$SIE_RERANK_MODEL" --preload "$SIE_RERANK_MODEL"
```

In a second terminal, run this from the Patch Slip project directory, then open `runs/compare/index.html`. Exit code 2 indicates the wrapped-help patch is held for review.

```sh
export SIE_BASE_URL=http://127.0.0.1:18971
export SIE_RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
python3 -B -m proofpatch --ranker compare --strategy history --out runs/compare
```

For SIE Serverless, set `SIE_API_KEY` in the environment, unset `SIE_BASE_URL`, and select a hosted model with `SIE_RERANK_MODEL`. The default hosted model is `Qwen/Qwen3-Reranker-0.6B`. A different model produces a different comparison. For authenticated self-hosting, set `SIE_LOCAL_API_KEY` for the private endpoint.

## Interpreting the evidence

The [captured run](../evidence/evidence.json) records the predicted order, scores, patch and test outcomes. The labeled symbol comes from the upstream fix and is used after verification to compute rank. A rank of 1 places that function first. Each patch below passed all four fixture tests.

| Click case | BM25 symbol rank | SIE symbol rank | BM25 trials | SIE trials |
|:--|--:|--:|--:|--:|
| Boolean option | 2 | 2 | 1 | 1 |
| Path diagnostic | 1 | 5 | 4 | 4 |
| Wrapped help | 1 | 10 | 1 | 1 |

Both modes verified the Boolean option and path diagnostic repairs. The wrapped-help patch fixed the reported behavior but broke a previously passing upstream assertion. Both runs held that patch for a maintainer. [Independent upstream suite results](upstream.md)

SIE took 3.56 seconds across three cases, compared with 2.54 seconds for BM25 in this recorded run. These times include setup, retrieval and verification on a warm local server. The general-purpose reranker placed the upstream-edited function lower in two cases. The history search found the same edits in both modes, with equal trial counts. Three selected regressions demonstrate the workflow and its decision to hold a conflicting change. Evaluating the ranker on future failures requires a larger held-out set.

The optional `--strategy model` mode uses a generation endpoint and Docker verification. The evidence above uses only the reranker and the history search. Use `SIE_REPAIR_MODEL` to choose the generation model, and `SIE_GENERATE_BASE_URL` if generation and reranking run on separate SIE servers.

[Superlinked local quickstart](https://superlinked.com/docs/quickstart) · [SIE HTTP interface](https://superlinked.com/docs/reference/api) · [SIE Serverless](https://superlinked.com/serverless/quickstart)
