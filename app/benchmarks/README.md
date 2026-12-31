# Evaluation

## Product support and discovery

The [comparison and timeline](../../docs/experiments.md#product-discovery) cover all 15 prompts. The [support cases](cases/displays.json) use automated answer and source checks. The [discovery cases](cases/lifestyle.json) use individual review criteria. The new run passed 2/5 automated checks and 2/10 discovery criteria. A separate [clean checkout](../../docs/experiments.md#independent-checkout-verification) passed 4/5 automated support checks. Both runs asked for the correct missing model in different words than the pattern expected.

## Original live browser baseline

**5 of 5 responses matched expectations. All 4 citations matched the source URLs and original passages.** This [Docker and Chromium run](../../docs/experiments.md#clean-checkout-test) used Gemini 3.5 Flash-Lite at commit `3bcaba2`. These five examples do not establish overall accuracy.

The demo uses 247 ViewSonic display records from [ENERGY STAR](../../docs/documents.md), a U.S. energy efficiency certification program. The records include product specifications but no warranty terms.

| Question | Expected | Observed | Citations | Time (s) |
| --- | --- | --- | ---: | ---: |
| What is the native resolution of the ViewSonic VP2768A? | 2560 × 1440 | 2560 × 1440 | 1 | 5.53 |
| What is its maximum USB-C power delivery in watts? | 90 W for the VP2768A | 90 W | 1 | 13.71 |
| Compare the maximum USB-C charging power in watts for VG2456 and VG2456a. | VG2456 45 W, VG2456a 90 W | 45 W and 90 W, respectively | 2 | 13.08 |
| What is the exact preset resolution of my monitor? | Ask for the model | Asked for the model | 0 | 8.97 |
| What is the warranty period for my VP2768A? | Report missing evidence | Reported no supporting record | 0 | 12.23 |

Only question 2 continued the previous chat. Times cover submission through receipt of the full response. The comparison was repeated to check the second citation. See the [test cases](cases/displays.json) for scoring rules.

## Everyday recommendations

The [recommendation cases](cases/lifestyle.json) are in English. Six independent questions are followed by a four-turn conversation about choosing three 27-inch monitors with at least 65 W of USB-C charging for gaming and working from home. The published results used the [original Traditional Chinese prompts](https://github.com/codepydog/viewsonic-ai-engineer-interview/blob/52d5245831e26e68d5bf0e2a628122a71a5982e1/app/benchmarks/cases/lifestyle.json) for the first six questions.

See the [initial results and citation review](lifestyle.md). Run from `app/` with a Gemini key. The pause reduces bursts of model calls. The default runner stops on HTTP 429. Add `--retry-rate-limit` to wait at least 61 seconds or the provider delay plus one second, whichever is longer, and retry once. The report keeps the first attempt under `prior_attempts` and continues after a second failure. This option only affects the benchmark.

```sh
uv run python -m benchmarks.evaluate --live --questions benchmarks/cases/lifestyle.json --pause 35 --retry-rate-limit --output ../local/benchmarks/recommendations.json
```

Each case has a `review` criterion because several products may qualify. For cited answers, `passages_match` checks the source URLs and text against local files. Review each recommendation against the cited specifications and earlier constraints. A matching quote alone cannot establish suitability.

## Automated E2E tests

| Test | Gemini | Coverage |
| --- | --- | --- |
| [Backend E2E](../tests/e2e/backend/test_live.py) | Live, opt-in | Question 1 only. Checks the answer, source URL and quoted passage through the API. |
| [Frontend E2E](../tests/e2e/frontend/test_chat.py) | Simulated | Uses a fictional EX100 to test the chat interface and API without a key. |

The [browser test questions](../tests/fixtures/questions.py) cover EX100 resolution, a USB-C follow-up and a missing warranty. “Which input should I use?” prompts the assistant to ask for the model. The tests also check citation links, restored history, retry after a rate limit and temporary key removal on mobile.

See [E2E setup and commands](../../docs/development.md#browser-tests) to run the automated tests.

## Run the benchmark

Run from `app/` with [GNU grep](../../docs/development.md) and the records in `../documents/`.

**Offline search** runs four searches for the sources in questions 1 through 3. It skips the last two questions and makes no Gemini calls.

```sh
uv run python -m benchmarks.evaluate
```

**Live API** sends questions and retrieved content to Gemini using `GEMINI_API_KEY`. Choose the first command for one question or the second for all five. The full run waits 25 seconds between questions and allows a single rate limit retry.

```sh
uv run python -m benchmarks.evaluate --live --limit 1 --output ../local/benchmarks/one.json
uv run python -m benchmarks.evaluate --live --pause 25 --retry-rate-limit --output ../local/benchmarks/full.json
```

## Read the results

| Metric | Interpretation |
| --- | --- |
| Search | `rank` is the expected file’s position in the first page of matching lines sorted by path. A missing path means the source is absent. A known path with no rank means it was absent from the first page. |
| Answer quality | The checks compare answer text, source URLs and original passages. Review the saved answers for meaning, correct model attribution and completeness. |
| Latency | `client_ms` covers the full streamed response inside FastAPI. It excludes browser transport and pauses. `model_ms` includes `generation_ms`. |
| **Prompt Cache Hit Rate** | `prompt_cache_hit_rate_pct` is the percentage of input tokens served from cache across all reported calls, including work before errors and retries. It is null if no input usage was reported. See the [measured rates](../../docs/experiments.md#prompt-cache-hit-rate). |
| Cost | Divide the estimated cost of all turns by the number of passing answers with citations. The report omits this metric if any cost is unknown or no cited answer passes. |

Keep reports out of Git because they can contain source text. The [local traces](../../docs/development.md#request-traces) include a case ID, a unique request ID for each attempt, stage timings and any reported usage. See [search results](../../docs/experiments.md#current-search-checks) and the [earlier live trial](../../docs/experiments.md#five-questions).

<details>
<summary>Other document sets and pricing assumptions</summary>

Use `--questions PATH` and `--documents PATH` together. The [manual and support questions](cases/manuals.json) require the corresponding official documents. Source URLs must match the local metadata.

Estimates use [standard text prices](https://ai.google.dev/gemini-api/docs/pricing) for Gemini 3.5 Flash-Lite and Helium as of December 31, 2026.

</details>
