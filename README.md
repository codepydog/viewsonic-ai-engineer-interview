# ViewSonic Product Guide

Ask a product question, follow up in the same conversation and inspect the original text behind the answer. The assistant asks for a model or region when needed and reports when it cannot find evidence.

The local demo uses 247 ViewSonic product records from the [ENERGY STAR Certified Displays dataset](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468). These cover display specifications. Manuals, FAQs and warranty policies are pending redistribution clearance.

## Run locally

Requires Docker with Compose, a local document collection and a [Gemini API key](https://aistudio.google.com/apikey). The `documents/` folder stays out of Git. On a fresh checkout, copy the prepared folder into the project root or [import an authorized archive](#document-preparation) before starting. An empty collection returns HTTP 503.

Copy `.env.example` to `.env` and set `GEMINI_API_KEY`. Leave `GEMINI_MODEL` at `gemini-3.5-flash-lite` or select `gemini-helium` if available on your account.

```sh
docker compose up
```

Open [localhost:8000](http://localhost:8000). The first build installs the dependencies and compiles the UI. The application mounts `documents/` read-only and rebuilds its SQLite catalog at startup. To use another local collection set `DOCUMENTS_DIR` in `.env` to its directory. Check [API health](http://localhost:8000/api/health) for the document count and key configuration. Restart after a document update. Run `docker compose up --build` after changing code.

For a temporary key, open **Settings → Model** at the bottom of the sidebar or type `/model` in chat. Paste a Gemini API key and select **Save**. It takes precedence for questions in this tab. **Clear key** or refresh to return to the server setting. The server key is never displayed.

## Try these questions

These questions were tested against the [VP2768A](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323), [VG2456](https://www.energystar.gov/productfinder/product/certified-displays/details/2349786) and [VG2456a](https://www.energystar.gov/productfinder/product/certified-displays/details/2378336) records. Results depend on the local collection.

1. What is the native resolution of the ViewSonic VP2768A?
2. What is its maximum USB-C power delivery in watts?
3. Compare the maximum USB-C charging power in watts for VG2456 and VG2456a.

## How it works

FastAPI serves the React UI and streams progress. A single Agno agent uses Gemini to select documents, search by keyword and read specific lines. SQLite supplies paths for exact model matches. The backend checks citations against the files read during that turn and returns original excerpts with source links. See [architecture, measurements and tradeoffs](ARCHITECTURE.md).

Chat history lives in a Docker volume, separate from the document catalog. A browser cookie identifies the conversation owner. Gemini receives the question, recent history and retrieved content. The runtime uses no other external service. Following an official link opens the publisher's website in your browser.

## Development

Use Python 3.14 with [uv](https://docs.astral.sh/uv/), Node.js 24 and npm. Run commands from the project root.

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

## Document preparation

The intended sources are [manuals](https://manuals.viewsonic.com/), [support articles](https://support.viewsonic.com/en/support/solutions) and [warranty policies](https://www.viewsonic.com/limited-warranties/). Use only documents authorized for the intended use. The importer reads a local archive and never crawls websites.

Place UTF-8 Markdown files under category folders such as `local/archive/manuals/`. Give each file a stable name, the following YAML header, an H1 title and the original document body. Use `models: []` for general articles.

```yaml
---
source_url: "<official HTTPS URL>"
models: ["<product model>"]
language: en
region: US
updated_at: null
retrieved_at: "<YYYY-MM-DD>"
summary: "<one sentence describing the document>"
---
```

For HTML input, pair each `.html` with a same-name `.yaml` file containing those fields. Optional `title` and `selector` fields specify a missing title and the CSS selector for the article. Review the converted headings, lists and tables before use.

```sh
uv run python -m scripts.ingest --import-from local/archive
uv run python -m scripts.ingest --check
```

Import merges files by relative path and regenerates `documents/INDEX.md` and the development catalog. To retire a document, remove its Markdown file and run `uv run python -m scripts.ingest`. Only the document catalog is rebuilt. Keep credentials, databases and other files outside the agent's document directory.

## Verification

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy backend
uv run pytest
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

The default tests run offline. Set `RUN_LIVE=1` and run `uv run pytest -m live` to use Gemini with the first benchmark question and its expected source. See [benchmark instructions](benchmarks/README.md) for the full question set, timing breakdown and cost estimates.

## Limitations

* The local prototype uses browser isolation without user accounts. Keep it on localhost.
* Workspace returns up to ten keyword matches per search and skips files over 500 KiB in content searches. The agent can still locate these by filename and read line ranges.
* Original excerpts show what the model read. Check whether each excerpt applies to the product and region.
* Every model turn counts toward the Gemini quota. A complex question can require several calls.
