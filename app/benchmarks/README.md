# Benchmark

## Latest English run

The assistant met all five support criteria. In discovery it asked one useful follow-up, but delivered no product recommendations. Five turns timed out, Gemini returned HTTP 503 three times and one draft failed citation verification.

| Scenario | Passed | Median response time | Prompt Cache Hit Rate | Estimated cost |
| --- | ---: | ---: | ---: | ---: |
| [Product support](cases/displays.json) | 5/5 | 2.26 s | 26.92% | $0.01718 |
| [Product discovery](cases/lifestyle.json) | 1/10 | 30.10 s | 50.72% | $0.09841 |

Gemini 3.5 Flash-Lite used the same 247 ENERGY STAR records for both scenarios. Support uses automated text and citation checks. Discovery uses a separate criterion for each turn. Errors count toward the total. See the [15 outcomes and timing](../../docs/experiments.md#english-benchmark). A separate [60-second trial](../../docs/experiments.md#would-60-seconds-help) stopped at the daily quota and is excluded here.

The original support check scored 4/5. It expected “which” and missed “What is the exact model of your monitor?” The revised check accepts common ways of asking for a model number. Rescoring the saved responses changed only that result.

## Two examples from the run

### Product support · Following up without repeating the model

**User** · What is the native resolution of the ViewSonic VP2768A?

**Assistant** · The native resolution of the ViewSonic VP2768A is 2560 x 1440 pixels.

**User** · What is its maximum USB-C power delivery in watts?

**Assistant** · The maximum USB-C power delivery for the ViewSonic VP2768A is 90 W.

The assistant carried the model number into the next turn and cited a different row in the [same product record](../../documents/certifications/VP2768A-4511323.md). Both values matched the source.

### Product discovery · Choosing a monitor without a model number

**User** · I’m looking for a new monitor for gaming and working from home. What would you recommend?

**Assistant** · What screen size, resolution, or specific features (like USB-C power delivery or high refresh rates) are you looking for in your new monitor?

This passed D07 because it asked for useful constraints. The shopper then specified RPGs and a 27-inch screen. The assistant read lines 1–40 of the VP2756-2K record but tried to cite lines 20–50. The backend rejected the draft, so the shopper received no recommendation on that turn.

## Run the benchmark

From `app/`, use [GNU grep](../../docs/development.md) and the records in `../documents/`. The offline check searches for the four expected sources across the first three questions. It makes no Gemini calls.

```sh
uv run python -m benchmarks.evaluate
```

For a live run, set `GEMINI_API_KEY`. Both commands send the questions and retrieved content to Gemini. Use `--limit 1` for a single prompt.

```sh
uv run python -m benchmarks.evaluate --live --pause 25 --retry-rate-limit --output ../local/benchmarks/full.json
uv run python -m benchmarks.evaluate --live --questions benchmarks/cases/lifestyle.json --pause 35 --retry-rate-limit --output ../local/benchmarks/recommendations.json
```

The runner pauses between turns. On HTTP 429, `--retry-rate-limit` waits at least 61 seconds or the provider delay plus one second, whichever is longer. It retries once and saves the first attempt in `prior_attempts`. Without this flag the runner stops on HTTP 429.

Discovery starts with six independent questions. Four turns then share a chat about gaming, home office use and laptop charging. Review each answer against its `review` criterion and the earlier constraints. A matching quote alone cannot establish suitability. The [original trial](lifestyle.md) used Traditional Chinese for the first six questions.

## Automated E2E tests

| Test | Gemini | Coverage |
| --- | --- | --- |
| [Backend E2E](../tests/e2e/backend/test_live.py) | Live, opt-in | Question 1 only. Checks the answer, source URL and quoted passage through the API. |
| [Frontend E2E](../tests/e2e/frontend/test_chat.py) | Simulated | Uses a fictional EX100 to test the chat interface and API without a key. |

The [browser test questions](../tests/fixtures/questions.py) cover EX100 resolution, a USB-C follow-up and a missing warranty. “Which input should I use?” prompts the assistant to ask for the model. The tests also check citation links, restored history, retry after a rate limit and temporary key removal on mobile.

See [E2E setup and commands](../../docs/development.md#browser-tests) to run the automated tests.

## Read the results

| Metric | Interpretation |
| --- | --- |
| Search | `rank` is the expected file’s position in the first page of matching lines sorted by path. A missing path means the source is absent. A known path with no rank means it was absent from the first page. |
| Answer quality | The checks compare answer text, source URLs and original passages. Review the saved answers for meaning, correct model attribution and completeness. |
| Latency | `client_ms` covers the full streamed response inside FastAPI. It excludes browser transport and pauses. `model_ms` includes `generation_ms`. |
| **Prompt Cache Hit Rate** | `prompt_cache_hit_rate_pct` is the percentage of input tokens served from cache across all reported calls, including work before errors and retries. It is null if no input usage was reported. See the [measured rates](../../docs/experiments.md#timing-and-usage). |
| Cost | The table totals reported usage, including failed turns. The runner separately reports cost per passing cited answer for support when all costs are available and at least one cited answer passes. |

Keep reports out of Git because they can contain source text. The [local traces](../../docs/development.md#request-traces) include a case ID, a unique request ID for each attempt, stage timings and any reported usage. See [search results](../../docs/experiments.md#current-search-checks) and the [earlier mixed-language trial](../../docs/experiments.md#product-discovery).

<details>
<summary>Other document sets and pricing assumptions</summary>

Use `--questions PATH` and `--documents PATH` together. The [manual and support questions](cases/manuals.json) require the corresponding official documents. Source URLs must match the local metadata.

Estimates use [standard text prices](https://ai.google.dev/gemini-api/docs/pricing) for Gemini 3.5 Flash-Lite and Helium as of December 31, 2026.

</details>
