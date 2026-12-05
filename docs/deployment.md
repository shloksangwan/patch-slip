# Run the review workspace

From the directory containing `compose.yaml`, run:

```sh
docker compose up --build
```

Open [localhost:8080](http://localhost:8080). The default requires Docker Compose and an initial download of the pinned Python image. It starts the browser workspace and its SQLite state. You can inspect recorded SIE runs and start fresh jobs using the offline baseline. Use a configured inference service for fresh SIE results.

The web container runs as a non-root user with a read-only application tree, an ephemeral test directory, a persistent state volume and no Docker socket. The public job API accepts bundled cases. Repository imports run through the separate CLI with Docker isolation. Client requests cannot supply arbitrary Python source, shell commands or test commands to the web worker.

## Optional local CPU reranker

```sh
SIE_BASE_URL=http://127.0.0.1:18971 \
SIE_RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2 \
docker compose --profile sie up --build
```

Wait for the model to preload before starting a live SIE job. The SIE container shares the web process's network namespace, allowing the app to call a loopback HTTP endpoint. Only the web port is published. This profile uses Superlinked's published Linux CPU image and a persistent model cache. It can take longer on Apple Silicon under x86 emulation. For a natively running server, follow the measured benchmark recipe. Pin an image digest via `SIE_CPU_IMAGE` for a frozen deployment. [Native setup](../evaluation/sie.md) · [Official Linux CPU image](https://superlinked.com/docs/quickstart)

## Hosted inference and direct launch

Copy `.env.example` to a private `.env` and set `SIE_API_KEY` and the appropriate `SIE_RERANK_MODEL`. Leave `SIE_BASE_URL` empty for SIE Serverless. Recreate the service with `docker compose up --build`. Model availability, usage and cost follow the connected service. No model key is stored in the repository.

You can run the server directly from the project directory with Python 3.12 and Git installed:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
PROOFPATCH_STATE="$PWD/state" .venv/bin/python -B -m proofpatch.server --host 127.0.0.1 --port 8080
```

For trusted local development, keep the default loopback binding. The web service enforces session ownership on every run. Compose binds the host port to loopback. For a shared deployment, put it behind an HTTPS reverse proxy. Forward traffic to the local port, retain the state volume and restrict administrative access. Check session ownership across two independent browsers before sharing. No external deployment is created by these instructions.

`docker compose down` stops the app and retains its data. Review records and approved local artifacts persist in the `state` volume. Avoid adding volume deletion options when keeping history.

## Render Blueprint

The included [Blueprint](../render.yaml) describes one Docker web service, a health check and a 1 GB persistent disk for SQLite. It assumes the contents of this project are at the repository root. Render's Starter compute and the disk are billed services. Review the provider's price before creating anything. Add hosted SIE secrets in the service environment if you want live inference. Existing evidence and local BM25 jobs work without them. No hosted deployment or public address is included in this repository. [Blueprint reference](https://render.com/docs/blueprint-spec) · [Render persistent disks](https://render.com/docs/disks)

## Verified here

The web image built from the pinned base with Git and Pydantic 2.14.4. Compose started the non-root service with the read-only application tree and persistent state volume. The container passed its declared health check, returned `{"status":"ok"}` on `/healthz` and HTTP 200 on the home page. A separate run verified the custom Git command inside Docker. The optional SIE profile passed Compose configuration validation. The published SIE benchmark used native macOS SIE. The Render Blueprint is prepared for deployment; there is no verified public endpoint.
