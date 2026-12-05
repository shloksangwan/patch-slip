# Inference inventory

| Function | Model or implementation | Evidence and availability |
|---|---|---|
| Shortlist and baseline | BM25 implemented in Python | Local deterministic text ranking. No model weights, server or credentials required. |
| Rerank candidate functions | `cross-encoder/ms-marco-MiniLM-L-6-v2` on local SIE | Used in the recorded six-run comparison. CPU, SIE 0.11.4, model revision `c5ee24cb16019beea0893ab7796b1df96625c6b8`. |
| Hosted reranking | `Qwen/Qwen3-Reranker-0.6B` or the model supplied through `SIE_RERANK_MODEL` | Configured Serverless default. A valid key and a model enabled on the selected endpoint are required. The local MiniLM results do not establish this model's performance. |
| Structured intake | Local parser; optional SIE chat model selected with `SIE_INTAKE_MODEL` | Configure a generation-capable endpoint for model extraction. Local parsing can produce a record without a model call. |
| Release-message check | `Qwen/Qwen3Guard-Gen-4B` when explicitly selected via `SIE_GUARD_MODEL` | An optional guard on the message release path. An unconfigured or unavailable guard must leave the message held. |
| Generate a repair | Model supplied via `SIE_REPAIR_MODEL` | Optional CLI path. Requests one structured edit and requires Docker verification. No single default generation model. |
| History repair | Python AST and earlier Git hunks | The recorded repair benchmark uses these edit operators. SIE ranks the code; history search and test subprocesses propose and check the patches. |

Check available models on the actual endpoint before running. Hosted credentials belong in a private environment file. The named CPU reranker can run locally without hosted credits. [SIE benchmark and model revision](../evaluation/sie.md) · [Official SIE catalog](https://superlinked.com/docs/)
