# Development

Use Python 3.14 with [uv](https://docs.astral.sh/uv/), Node.js 24 and npm. Run commands from the project root with the [local documents](documents.md) in place.

```sh
uv sync --locked
uv run uvicorn backend.app.main:app --reload
```

In a second terminal, start the frontend. Vite proxies API requests to port 8000.

```sh
cd frontend
npm ci
npm run dev
```

To run a single question without starting either server, use `uv run python -m backend.agent "What is the native resolution of the VP2768A?"`. This sends a real request to Gemini.

## Configuration

The server reads `GEMINI_API_KEY` from the environment or `.env`. The default model is `gemini-3.5-flash-lite`. Set `GEMINI_MODEL=gemini-helium` to try Helium if available on your account. A temporary key in **Settings → Model** takes precedence in the current tab until you select **Clear key** or refresh.

Run `docker compose up --build` after code changes. Chat history persists in a Docker volume. A browser cookie identifies the conversation owner. Keep the prototype on localhost.

## Verification

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy backend
uv run pytest
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

The default tests run offline. Set `RUN_LIVE=1` and run `uv run pytest -m live` to use Gemini with the first benchmark question and its expected source. See [benchmark instructions](../benchmarks/README.md) for the full question set, timing breakdown and cost estimates.

Gemini receives the question, recent history and retrieved content. Complex questions can use several calls. Check that each quoted passage applies to the requested model and region.
