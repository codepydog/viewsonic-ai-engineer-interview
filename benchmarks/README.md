# Evaluation

Run from the project root with the local certification records in `documents/`. Each entry in [the display questions](cases/displays.json) pairs a prompt with a regular expression for the expected answer and a list of evidence checks. Each evidence check links to an official source and supplies a search term and a pattern for the expected original passage. A follow-up reuses the previous session. The final two cases should request clarification and report missing evidence respectively. The separate [manual and support questions](cases/manuals.json) require the corresponding official documents.

```sh
uv run python -m benchmarks.evaluate
uv run python -m benchmarks.evaluate --live --limit 1 --output local/benchmarks/one.json
uv run python -m benchmarks.evaluate --live --pause 30 --output local/benchmarks/full.json
```

The offline command times one Agno Workspace content search per evidence check and records the expected document's rank in the first ten hits. It skips questions without a search target. A null path means the collection lacks the source. A null rank with a known path indicates a search miss. Repeat terms correspond to different prompts. No Gemini calls are made.

The second command sends one question and retrieved content to Gemini using the configured key. Remove `--limit 1` to run the full set. Use `--pause 30` to space requests on a limited quota. The timer excludes this pause and the run stops at the first rate limit. Use `--questions PATH` and `--documents PATH` together to evaluate another corpus. Expected URLs must match the local metadata. The benchmark uses temporary databases and FastAPI's in-process client. `client_ms` includes the complete streamed response without network transport between the browser and API. `generation_ms` is included in `model_ms`.

Inspect the saved answers and passages before reporting accuracy. The checks match text, source URLs and original excerpts. A reviewer must still verify meaning, product attribution and completeness. Cost estimates use [standard text prices](https://ai.google.dev/gemini-api/docs/pricing) for Gemini 3.5 Flash-Lite and Helium as of December 31, 2026. Total estimated cost across all turns is divided by passing factual turns. The report omits this figure for incomplete usage data, other models or no grounded passes. Benchmark reports may contain source text and stay out of Git.

## Local results

On December 31, 2026, Gemini 3.5 Flash-Lite answered five prompts against 247 [ENERGY STAR display records](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468). Requests were spaced 30 seconds apart. The times below exclude that pause.

| Case | Observed result | Model calls | Tool calls | Input tokens | Output tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| VP2768A resolution | 2560 × 1440 | 2 | 1 | 2,563 | 162 | 2.20 |
| Follow-up on USB-C power | 90 W | 4 | 3 | 4,998 | 231 | 3.23 |
| VG2456 vs VG2456a | 45 W vs 90 W | 5 | 4 | 23,759 | 351 | 4.26 |
| Unspecified monitor | Asked for the model | 2 | 1 | 6,969 | 59 | 1.79 |
| Warranty period | Reported missing evidence | 3 | 2 | 4,395 | 108 | 4.64 |

All three factual answers matched their expected sources and all four passages matched the local files. The other two responses correctly omitted citations. The five turns cost an estimated $0.0124 at listed rates, or $0.0041 per resolved factual question. This small sample does not establish a general accuracy rate or latency distribution.
