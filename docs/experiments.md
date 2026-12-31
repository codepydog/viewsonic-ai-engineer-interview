# Experiments

These results support the [architecture decisions](../ARCHITECTURE.md). The local collection contained 247 [ENERGY STAR records](documents.md) for ViewSonic displays, totaling 490,840 bytes of Markdown excluding the generated index. The live trials below used Agno Workspace for keyword search. After switching to GNU grep, I repeated the offline retrieval checks only.

See the [benchmark instructions](../app/benchmarks/README.md) for the current test cases and commands. The browser traces and tool comparison were separate development experiments.

## Exact model lookup

I asked “What is the native resolution of the ViewSonic VP2768A?” in a new browser conversation on December 31, 2026. The local Docker application used Gemini 3.5 Flash-Lite with minimal thinking and 247 display records. The answer matched the [VP2768A record](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323) at 2560 × 1440 pixels.

A literal search for `VP2768A` also returns the `VP2768a-4K` record. I tested whether giving the agent an exact catalog match would avoid unnecessary searches. All three browser runs returned the correct answer.

| Candidate paths from SQLite | Model calls | Input tokens | Browser time (s) |
| --- | ---: | ---: | ---: |
| No | 6 | 9,099 | 17.45 |
| Yes | 2 | 2,563 | 2.58 |
| Yes, repeat | 2 | 2,563 | 7.52 |

The first run used four file listings or searches before reading the document. Both later runs went directly to the file. The repeated call count and token savings explain why I kept this optimization. Three runs on one question cannot establish a typical speedup.

## Request latency

The following breakdown covers the run that took 2.58 seconds. The agent read the file directly, so this trace cannot measure the effect of changing the keyword search tool.

| Stage | Measured time (ms) |
| --- | ---: |
| Request preparation | 5.0 |
| SQLite checks and exact model lookup | 18.5 |
| Gemini selects a tool | 1,400.4 |
| Keyword search (not invoked) | 0.0 |
| Read the matching file | 11.7 |
| Gemini generates the answer | 905.9 |
| Verify and extract the citation | 4.1 |
| Other backend work including Agno session handling | 219.4 |
| Browser and HTTP overhead | 12.4 |
| **Total** | **2,577.4** |

The browser timer ran from submitting the question to receiving the final response body. Backend timers use a monotonic clock. The two overhead rows are residuals. Generation is the final Gemini call, included in the 2,306.3 ms spent on the model. Tool durations can overlap for parallel requests. This turn used one tool.

## Search tools

I searched for `VP2768A` in the same directory mounted in Docker. Each tool returned two matches. Times include local invocation and are medians of ten runs after one warmup per tool. A separate 586 KiB Markdown file contained a unique phrase on line 60,001.

| Tool | Median search time (ms) | Found the large file match | Implementation considerations |
| --- | ---: | --- | --- |
| Agno Workspace | 1,075 | No | Built in, but the installed version skips files over 500 KiB during search. |
| GNU grep | 256 | Yes | Fastest in this test and already included in the Docker base image. |
| ripgrep | 280 | Yes | Requires an extra package in Docker. Sorting by path disabled parallel search in this test. |

This was a preliminary comparison. The GNU grep test counted matching lines directly. The ripgrep wrapper also sorted paths and formatted results. The 24 ms difference cannot establish which engine is faster under identical conditions.

### Current search checks

The [offline evaluation](../app/benchmarks/cases/displays.json) made four evidence checks using GNU grep. The expected document came first in all four. Two checks share the same query because the resolution and charging questions use the same record.

| Query | Expected record | Checks | Position after sorting by path |
| --- | --- | ---: | ---: |
| VP2768A | 4511323 | 2 | 1 |
| VG2456 | 2349786 | 1 | 1 |
| VG2456a | 2378336 | 1 | 1 |

This checks whether the expected file reaches the agent. It does not measure relevance ranking or answer accuracy. The [search tests](../app/tests/unittest/test_search.py) also cover long documents, result limits and literal search terms.

## Model trial

The first question asked for the VP2768A resolution. Two Helium requests reached the 30 second deadline and another returned HTTP 503. Gemini 3.5 Flash-Lite returned the correct resolution and passage in 9.61 seconds on its first attempt. These observations reflect service availability at the time. A fair comparison would repeat the same questions under similar quota and load conditions.

## Five questions

On December 31, 2026, Gemini 3.5 Flash-Lite answered five prompts against 247 [ENERGY STAR display records](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468). The benchmark waited 30 seconds between requests and measured each turn through FastAPI’s in-process client. The times below exclude that pause.

| Case | Observed result | Model calls | Tool calls | Input tokens | Output tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| VP2768A resolution | 2560 × 1440 | 2 | 1 | 2,563 | 162 | 2.20 |
| Follow-up on USB-C power | 90 W | 4 | 3 | 4,998 | 231 | 3.23 |
| VG2456 vs VG2456a | 45 W vs 90 W | 5 | 4 | 23,759 | 351 | 4.26 |
| Unspecified monitor | Asked for the model | 2 | 1 | 6,969 | 59 | 1.79 |
| Warranty period | Reported missing evidence | 3 | 2 | 4,395 | 108 | 4.64 |

All three factual answers matched their expected sources and all four passages matched the local files. The other two responses correctly omitted citations. The comparison question used 9,882 cached input tokens. Accounting for the [cached input rate](../app/benchmarks/evaluate.py), the five turns cost an estimated $0.0124 at listed rates, or $0.0041 per resolved factual question. This small sample does not establish a general accuracy rate or latency distribution.

## Conversation history

**Planned.** The earlier five questions used a three-turn window. Of 42,684 input tokens, 9,882 were cached (23.2%). All cached tokens came from one comparison question with five model calls. The follow-up recorded zero. These totals cannot isolate cache reuse across turns.

Replay the same conversations with history windows of 3, 10 and 20 turns. Keep the model, documents, instructions and time between turns fixed. Start each run in a new session and rotate the order of configurations across repeats.

| Scenario | What to verify |
| --- | --- |
| Ask about charging power after 2, 5 or 12 intervening turns | The answer cites the original model or asks for clarification when the model is no longer clear. |
| Switch from VG2456 to VG2456a, then ask about power | The answer uses the latest model and its source. |
| Introduce unrelated questions before a follow-up | Older details do not override the current question. |

Record input and cached tokens for each model call. Report the first call of each turn separately from later tool calls. Compare correct answers with valid citations, unnecessary clarifications, p95 latency and total cost per resolved question. Prefer the shortest window that preserves follow-up quality at an acceptable cost and latency.

## Rate limits

In a separate run without the pause, the first three questions used 5, 6 and 6 model calls. The last two returned HTTP 429. The provider reported a limit of 15 requests per minute on the test account. Both questions succeeded in a later window.

The paced run used 16 model calls for five turns. At that mix, 15 requests per minute divided by 3.2 calls per turn gives about 4.7 turns per minute before allowing for retries or other traffic. This is a quota estimate. No load test was run.

## Model reference

| Model | Focus | Input (USD/1M tokens) | Output (USD/1M tokens) | Output speed (tokens/s) |
| --- | --- | ---: | ---: | ---: |
| [Gemini Carbon](https://artificialanalysis.ai/models/gemini-4-carbon) | Complex reasoning | $4.00 | $20.00 | 70 |
| [Gemini Neon](https://artificialanalysis.ai/models/gemini-4-neon) | Reasoning and speed | $3.00 | $15.00 | 103 |
| [Gemini Helium](https://artificialanalysis.ai/models/gemini-helium) | Efficient tool use | $1.50 | $7.50 | 220 |
| [Gemini Hydrogen](https://artificialanalysis.ai/models/gemini-4-hydrogen) | General agent tasks | $1.50 | $7.50 | 188 |
| [Gemini 3.8 Flash](https://artificialanalysis.ai/models/gemini-3-8-flash) | Complex agent tasks | $0.75 | $3.75 | 94 |
| [Gemini 3.6 Flash](https://artificialanalysis.ai/models/gemini-3-6-flash) | General tasks | $0.75 | $3.75 | 177 |
| **[Gemini 3.5 Flash-Lite](https://artificialanalysis.ai/models/gemini-3-5-flash-lite)** | Low cost and high throughput | $0.30 | $2.50 | 321 |
| [Gemini 3.1 Flash-Lite](https://artificialanalysis.ai/models/gemini-3-1-flash-lite) | Low cost for simple tasks | $0.25 | $1.50 | 337 |

The table records [Google’s standard API prices](https://ai.google.dev/gemini-api/docs/pricing) as of December 31, 2026. Output includes thinking tokens. Model links point to external Artificial Analysis measurements. Generation speed depends on the test settings and excludes the time this application spends on other calls and tools.
