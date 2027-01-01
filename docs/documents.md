# Documents

The local demo uses 247 ViewSonic records from the [ENERGY STAR Certified Displays dataset](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468). Product manuals, FAQs and warranty policies are pending redistribution clearance.

For the first two [demo questions](../README.md#try-it), the [VP2768A product page](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323) shows the resolution but omits charging power. Select **Full record (JSON)** to check `maximum_power_delivery_w` in the [official dataset](https://data.energystar.gov/resource/qbg3-d468.json?pd_id=4511323). Both links use the same certification ID. The app searches the bundled snapshot, so later updates to the live dataset may differ.

## Bundled collection

Each Markdown file contains specifications from one certification record. The [document index](../documents/INDEX.md) links each record to its original ENERGY STAR page.

Docker Compose uses the bundled `documents/` folder by default. Set `DOCUMENTS_DIR` in `.env` to use a different collection. The application mounts it read-only and rebuilds the SQLite catalog at startup. Restart after changing files and check the document count at [API health](http://localhost:8000/api/health). An empty collection returns HTTP 503.

## Redistribution

The [dataset metadata](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468/about_data) lists the [EPA Standard Open Data License](https://edg.epa.gov/EPA_Data_License.html). Under that policy, data produced by the EPA is generally in the public domain in the United States unless otherwise specified.

The demo republishes factual specifications such as screen size, resolution and power delivery in Markdown. The [U.S. Copyright Office](https://www.copyright.gov/help/faq/faq-protect.html) explains that copyright can protect how facts are expressed, but does not protect the facts themselves.

This assessment covers the 247 bundled records only. It does not establish permission to reproduce website screenshots, product manuals, FAQs or warranty policies. The [project license](../LICENSE) applies only to the original code and documentation.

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

The agent decides how much information to request. The generated index is excluded from the tools.

| Tool | What the agent gets |
| --- | --- |
| `list_files` | Paths, titles and summaries, optionally restricted by folder or filename pattern. |
| `search_content` | GNU grep finds files containing a literal phrase, ignoring case. Return file paths or matching line numbers with short excerpts and up to three neighboring lines on each side. Use `require` for additional phrases in the same file or `files` for a shortlist. |
| `read_file` | Original numbered lines from a relative Markdown path. Choose `start_line` and `line_count` for up to 120 lines per call. |

List and search default to 20 results. Follow `next_offset` until it is null to exhaust the matches. Tool responses are bounded at about 16,000 characters. Continue reading at the next line or, for a single oversized line, resume at the supplied character offset on that line. A turn may run out of tool calls before it sees every page.

Only a fresh read can support a citation. The backend checks the file digest and inclusive line range, then copies the original text. An answer can cite up to four passages of at most 30 lines and 3,000 characters each. A recommendation must identify a cited file. The backend builds its card from two-column specification rows in those passages and omits a card if no suitable rows exist.
