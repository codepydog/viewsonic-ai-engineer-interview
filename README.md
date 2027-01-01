# ViewSonic AI Engineer Take-Home Assignment

ViewSonic’s AI Engineer take-home assignment asks candidates to build a Gemini assistant that answers questions from public documents and shows the passages supporting each answer.

The assignment leaves the topic open. I chose ViewSonic product support and built an agent that helps users look up display specifications, compare models and verify answers against the original documents.

See the [requirements checklist](docs/REQUIREMENTS_CHECKLIST.md) for the assignment requirements and system design questions.

## Demo

![A VP2768A resolution question and USB-C follow-up with both ENERGY STAR citations expanded](docs/assets/chat-demo.png)

Select **Open source document** to see the [VP2768A resolution highlighted][resolution] in supported browsers. For fields missing from the product page, select **Full record (JSON)** and check [`maximum_power_delivery_w`](https://data.energystar.gov/resource/qbg3-d468.json?pd_id=4511323) for USB-C charging power.

[![ENERGY STAR highlights Native Resolution (pixels) and 2560 x 1440](docs/assets/source-highlight.png)][resolution]

[resolution]: https://www.energystar.gov/productfinder/product/certified-displays/details/4511323#:~:text=Native%20Resolution%20(pixels),2560%20x%201440

<details>
<summary>Compare USB-C charging across two models</summary>

The [VG2456](https://data.energystar.gov/resource/qbg3-d468.json?pd_id=2349786) delivers up to 45 W and the [VG2456a](https://data.energystar.gov/resource/qbg3-d468.json?pd_id=2378336) up to 90 W. This [benchmark replay](docs/experiments.md#english-benchmark) shows the evidence for each model.

![Two product cards with the charging limits and their original ENERGY STAR passages](docs/assets/comparison.png)

</details>

## Data source

The demo uses the public [ENERGY STAR Certified Displays](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468) dataset because each ViewSonic display has a certification ID that links its specifications to an official record.

The [records](documents/INDEX.md) are included in the repository. No separate import is required. See [Documents](docs/documents.md) for source and licensing details.

## Quick start

Start from the repository root. You can enter a [Gemini API key](https://aistudio.google.com/apikey) in the UI after startup. For a persistent server key, first copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

```sh
docker compose up
```

Check [API health](http://localhost:8000/api/health) for the document count, then open [localhost:8000](http://localhost:8000). For a temporary key, open **Settings → Model**, paste your key and select **Save**. Refresh to clear it. Chat history and [request traces](docs/development.md#request-traces) stay in the local Docker volume.

## Try it

1. Ask “What is the native resolution of the ViewSonic VP2768A?” and press **Enter**.
2. In the same chat, ask “What is its maximum USB-C power delivery in watts?”
3. Select **New chat** and ask “What is the warranty period for my VP2768A?” The demo records contain no warranty terms. Reopen the first conversation under **Recent chats**.

## Architecture

![The local agent searches manually imported files, uses separate SQLite databases for the catalog and chat history, and calls Gemini.](docs/assets/architecture.svg)

Gemini guides the agent’s search through local files. SQLite stores the document catalog and chat history. Before showing an answer, the backend checks each citation and extracts the original text from the file.

- [Architecture and design decisions](ARCHITECTURE.md)
- [Benchmarks](app/benchmarks/README.md) cover product questions and experimental product recommendations.
- [Documents](docs/documents.md)
- [Development and testing](docs/development.md)

## License

Copyright (c) 2026 codepydog

The original code and documentation are available under the [MIT + No Capture License (MITNC-1.1)](LICENSE).

**SPDX identifier** `LicenseRef-MITNC-1.1`

## Attribution

Third-party materials and trademarks remain subject to their respective terms.

This independent interview project is not an official ViewSonic product.
