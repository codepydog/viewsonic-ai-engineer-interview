# Development

Use Python 3.14 with [uv](https://docs.astral.sh/uv/), Node.js 24, npm and GNU grep. The Docker image already includes GNU grep. For local development, check `grep --version`. On Windows, Git Bash includes GNU grep. Run development and test commands from `app/` with the [local documents](documents.md) in place.

```sh
uv sync --locked
uv run uvicorn backend.api.main:app --reload
```

In a second terminal, start the frontend from `app/`. Vite proxies API requests to port 8000.

```sh
cd frontend
npm ci
npm run dev
```

To run a single question without starting either server, use `uv run python -m backend.agent "What is the native resolution of the VP2768A?"`. This sends a real request to Gemini.

## Configuration

The server reads `GEMINI_API_KEY` from the environment or `.env` at the repository root. The default model is `gemini-3.5-flash-lite`. Set `GEMINI_MODEL=gemini-helium` to try Helium if available on your account. A temporary key in **Settings → Model** takes precedence in the current tab until you select **Clear key** or refresh.

Run `docker compose up --build` from the repository root after code changes. Chat history persists in a Docker volume. A browser cookie identifies the conversation owner. Keep the prototype on localhost.

## Request traces

The API returns `X-Request-ID`. Local development writes one JSON file per request under `local/traces/`. Docker writes to `/srv/data/traces` in the storage volume. To inspect a run, use `docker compose exec assistant ls /srv/data/traces` from the repository root. Keep the files private. They contain questions, conversation context, model responses, retrieved text and tool arguments. The logger screens credentials and omits hidden reasoning. Treat traces as sensitive even after redaction.

The `calls` list records stage timestamps, durations and failures. Match a benchmark row to its file by `request_id`. Provider usage may be missing for failed calls. Invalid requests omit the rejected body. Console logs summarize timings.

Local Python settings use `QA_TIMEOUT` (30 seconds), `QA_TOOL_LIMIT` (10), `QA_CONTEXT_BUDGET` (800,000 estimated tokens) and `QA_TRACE_DIR`. The model call limit is one more than the tool limit. The compaction threshold triggers an attempt to shrink old tool results. It is neither a tokenizer nor a hard input cap.

## Verification

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy backend
uv run pytest
node --test tests/unittest/frontend/*.test.mjs
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

| Test directory | Coverage |
| --- | --- |
| `tests/unittest/backend/` | Python tests for the API, agent, documents, search and benchmark scoring |
| `tests/unittest/frontend/` | Node tests for card URLs and highlighted source links |
| `tests/e2e/backend/` | API tests with real Gemini responses (opt-in) |
| `tests/e2e/frontend/` | Chromium tests across the UI and API with simulated Gemini responses |
| `tests/fixtures/` | Shared sample documents, questions and model responses |

`uv run pytest` runs backend unit tests by default. GitHub Actions runs both unit suites and offline browser tests on pushes and pull requests without a Gemini key.

### Browser tests

Install Chromium once and build the UI before running the tests.

```sh
uv run playwright install chromium --only-shell
npm --prefix frontend run build
uv run pytest tests/e2e/frontend
```

The browser tests start FastAPI on a temporary port with isolated SQLite files. They exercise citation navigation, follow-ups, restored history, mobile tables, product cards, unsafe Markdown, retries and temporary keys. Gemini responses and the external source page use fixtures. No API key or local document collection is required.

For a real Gemini request, configure the key and documents, set `RUN_LIVE=1` and run `uv run pytest tests/e2e/backend -m live`. This checks the first benchmark answer and its source. See [benchmark instructions](../app/benchmarks/README.md) for the full question set, timing breakdown and cost estimates.

Gemini receives the question, recent history and retrieved content. Complex questions can use several calls. Check that each quoted passage applies to the requested model and region.
