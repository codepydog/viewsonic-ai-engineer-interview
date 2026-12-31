# Documents

The local demo uses 247 ViewSonic records from the [ENERGY STAR Certified Displays dataset](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468). The [VP2768A record](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323) supports the first two questions in the [demo](../README.md#try-it). Product manuals, FAQs and warranty policies are pending redistribution clearance.

## Bundled collection

The [document index](../documents/INDEX.md) links each included record to its source. The records are a Markdown extract of the dataset, which links to the [EPA data license](https://edg.epa.gov/EPA_Data_License.html). The project license covers the original code and documentation only.

Docker Compose uses the bundled `documents/` folder by default. Set `DOCUMENTS_DIR` in `.env` to use a different collection. The application mounts it read-only and rebuilds the SQLite catalog at startup. Restart after changing files and check the document count at [API health](http://localhost:8000/api/health). An empty collection returns HTTP 503.

## Import a local archive

Run the following commands from `app/` with [uv](https://docs.astral.sh/uv/) and Python 3.14.

The intended sources are [manuals](https://manuals.viewsonic.com/), [support articles](https://support.viewsonic.com/en/support/solutions) and [warranty policies](https://www.viewsonic.com/limited-warranties/). Use only documents authorized for the intended use. The importer reads a local archive and never crawls websites.

Place UTF-8 Markdown files under category folders such as `../local/archive/manuals/`. Give each file a stable name, the following YAML header, an H1 title and the original document body. Use `models: []` for general articles.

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
uv run python -m scripts.ingest --import-from ../local/archive
uv run python -m scripts.ingest --check
```

Import merges files by relative path and regenerates `../documents/INDEX.md` and the development catalog. To retire a document, remove its Markdown file and run `uv run python -m scripts.ingest`. Only the document catalog is rebuilt. Keep credentials, databases and other files outside the agent's document directory.

## Search limits

The search tool uses GNU grep to find literal text in Markdown files, ignoring case and excluding the generated index. It returns the first matching line from up to ten files in path order. Agno Workspace reads the original lines for verification.
