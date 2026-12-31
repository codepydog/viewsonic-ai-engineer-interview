# ViewSonic AI Engineer Take-Home Assignment

Ask about a ViewSonic display or describe what you need. The assistant compares products, cites the original specifications and tells you when it cannot find evidence.

## Demo

![A VP2768A resolution question and USB-C follow-up with both ENERGY STAR citations expanded](docs/assets/chat-demo.png)

Select **Open source document** to verify an answer. In supported browsers, the [ENERGY STAR page for the VP2768A][resolution] opens with the cited resolution highlighted.

[![ENERGY STAR highlights Native Resolution (pixels) and 2560 x 1440](docs/assets/source-highlight.png)][resolution]

[resolution]: https://www.energystar.gov/productfinder/product/certified-displays/details/4511323#:~:text=Native%20Resolution%20(pixels),2560%20x%201440

<details>
<summary>See a recommendation with a comparison table and source cards</summary>

A shopper asks in Traditional Chinese for a sharper 27-inch gaming display. This replay of a [live benchmark response](docs/experiments.md#product-discovery) shows how to compare three options and open their records.

![A comparison of three 27-inch 4K monitors with specifications copied from their cited ENERGY STAR records](docs/assets/discovery.png)

</details>

## Quick start

The demo includes [247 ENERGY STAR display records](documents/INDEX.md). No separate import is required.

Start from the repository root. You can enter a [Gemini API key](https://aistudio.google.com/apikey) in the UI after startup. For a persistent server key, first copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

```sh
docker compose up
```

Check [API health](http://localhost:8000/api/health) for the document count, then open [localhost:8000](http://localhost:8000). For a temporary key, open **Settings → Model** or type `/model`, paste your key and select **Save**. Refresh to clear it. Chat history and [request traces](docs/development.md#request-traces) stay in the local Docker volume.

## Try it

1. Ask “What is the native resolution of the ViewSonic VP2768A?” and press **Enter**.
2. In the same chat, ask “What is its maximum USB-C power delivery in watts?”
3. Select **New chat** and ask “What is the warranty period for my VP2768A?” The demo records contain no warranty terms. Reopen the first conversation under **Recent chats**.

## Architecture

![The local agent searches manually imported files, uses separate SQLite databases for the catalog and chat history, and calls Gemini.](docs/assets/architecture.svg)

Gemini guides the agent’s search through local files. SQLite stores the document catalog and chat history. Before showing an answer, the backend checks each citation and extracts the original text from the file.

- [Architecture and design decisions](ARCHITECTURE.md)
- [Benchmarks](app/benchmarks/README.md)
- [Documents](docs/documents.md)
- [Development and testing](docs/development.md)

See the [requirements checklist](docs/REQUIREMENTS_CHECKLIST.md) for the assignment requirements and system design questions.

## License

Copyright (c) 2026 codepydog

The original code and documentation are available under the [MIT + No Capture License (MITNC-1.1)](LICENSE).

**SPDX identifier** `LicenseRef-MITNC-1.1`

## Data and attribution

The demo uses [ENERGY STAR Certified Displays](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468) data. Third-party materials and trademarks remain subject to their respective terms.

This independent interview project is not an official ViewSonic product.
