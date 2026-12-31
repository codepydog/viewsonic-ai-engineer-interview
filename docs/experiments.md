# Experiments

These results support the [architecture decisions](../ARCHITECTURE.md). The local collection contained 247 [ENERGY STAR records](documents.md) for ViewSonic displays, totaling 490,840 bytes of Markdown excluding the generated index. The original 22 timed requests used Agno Workspace for keyword search. The [clean checkout test](#clean-checkout-test) used GNU grep and a ten-turn history window. Its timings are separate from the original sample.

See the [benchmark instructions](../app/benchmarks/README.md) for the current test cases and commands. The browser traces and tool comparison were separate development experiments.

## Clean checkout test

I cloned commit `3bcaba2` from GitHub, supplied the test key through `GEMINI_API_KEY` and ran Docker Compose with a new storage volume and a separate local port. The health endpoint reported 247 documents and Gemini 3.5 Flash-Lite. No manual import was needed.

I submitted the [five display prompts](../app/benchmarks/cases/displays.json) in Chromium. The power question reused the resolution conversation. The remaining questions started new chats. Browser timings run from submission to receipt of the response body.

| Case | Observed result | Citations | Gemini calls | Seconds |
| --- | --- | ---: | ---: | ---: |
| VP2768A resolution | 2560 × 1440 | 1 | 2 | 5.53 |
| USB-C follow-up | 90 W | 1 | 6 | 13.71 |
| Warranty | Reported missing evidence | 0 | 3 | 12.23 |
| VG2456 vs VG2456a | 45 W vs 90 W | 2 | 4 | 13.08 |
| Unspecified monitor | Asked for the model | 0 | 3 | 8.97 |

All five responses matched the expected text patterns. All four citations matched the expected URLs and local source passages. Reopening the first chat after a reload restored both citations. The comparison was repeated after the browser test initially expected the second citation to be expanded by default. The table shows the completed check after opening that citation. These examples verify the demo flow and do not establish a general accuracy rate.

## Exact model lookup

I asked “What is the native resolution of the ViewSonic VP2768A?” in a new browser conversation on December 31, 2026. The local Docker application used Gemini 3.5 Flash-Lite with minimal thinking and 247 display records. The answer matched the [VP2768A record](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323) at 2560 × 1440 pixels.

A literal search for `VP2768A` also returns the `VP2768a-4K` record. I tested whether giving the agent an exact catalog match would avoid unnecessary searches. All three browser runs returned the correct answer.

| Candidate paths from SQLite | Model calls | Input tokens | Browser time (s) |
| --- | ---: | ---: | ---: |
| No | 6 | 9,099 | 17.45 |
| Yes | 2 | 2,563 | 2.58 |
| Yes, repeat | 2 | 2,563 | 7.52 |

The first run used four file listings or searches before reading the document. Both later runs went directly to the file. The repeated call count and token savings explain why I kept this optimization. Three runs on one question cannot establish a typical speedup.

## Citation check

I asked the local catalog for the VG2456 and got only the VG2456 record (45 W). I then simulated a read of the VG2456a power specification (90 W) and passed a draft attributing 90 W to the VG2456 to the [citation verifier](../app/backend/agent/agent.py). It accepted the draft because the cited line was genuine and marked as read. This offline test isolates the verifier. It does not measure how often Gemini confuses the two models.

## Request latency

See [all recorded request times](#all-recorded-request-times) for the stage totals and end-to-end results.

![Browser latency for the same question across three runs](assets/request-latency.png)

Requests 11 and 22 both read the matching file directly. The final Gemini call took 0.91 seconds in one run and 6.43 seconds in the other. That explains most of the difference in total time despite the same number of calls.

Tool decisions include all Gemini calls before the final reply. These calls can interpret the question, review results and select tools. The timers measure each API round trip and cannot isolate those internal steps. Search and read measure the local tools separately. Other time includes preparation, SQLite, citation checks and remaining backend and client time.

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

This checks whether the expected file reaches the agent. It does not measure relevance ranking or answer accuracy. The [search tests](../app/tests/unittest/backend/test_search.py) also cover long documents, result limits and literal search terms.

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

Use the current ten-turn window as the baseline. Replay the same conversations with three and twenty turns, then with Agno’s token-based compaction replacing the fixed window. Keep the same read limits for this comparison. Keep the model, documents, instructions and time between turns fixed. Start each run in a new session and rotate the order of configurations across repeats.

| Scenario | What to verify |
| --- | --- |
| Ask about charging power after 2, 5 or 12 intervening turns | The answer cites the original model or asks for clarification when the model is no longer clear. |
| Switch from VG2456 to VG2456a, then ask about power | The answer uses the latest model and its source. |
| Introduce unrelated questions before a follow-up | Older details do not override the current question. |
| Cross the compaction threshold during a long session | Verify that compaction ran, that the correct model survives and that the answer cites freshly read lines from the original file. |

Separately, compare the current 120-line and 16,000-character limits with larger bounded reads under both history policies. Use long manuals and a single oversized result. Reserve tokens for the next tool result and answer. Check that the agent can narrow a read without losing the evidence or exceeding the turn deadline.

Record input and cached tokens for each model call. Report the first call of each turn separately from later tool calls. Compare correct answers with valid citations, unnecessary clarifications, p95 latency and total cost per resolved question. Include summarization calls, cache usage and retries in cost and timing. Track overflow errors and how often a read exceeds its limit. Adopt the hybrid policy only if it preserves citation accuracy and improves follow-ups or reduces unnecessary calls at acceptable cost and latency.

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

## All recorded request times

The saved live runs contain 22 client timings. Seventeen completed turns include stage totals. Five errors have only client timings. Two other Helium attempts appear in logs (one timeout and one 503) without comparable client timings, so they are excluded. No complete per-call timeline survives for these runs.

IDs follow report save order and question order within each report. Request 01 used Helium. The rest used Gemini 3.5 Flash-Lite. Only 10, 11 and 22 ran in a browser. FastAPI TestClient measured the in-process API with real Gemini calls. Each bar starts at zero and groups repeated operations by activity. The segments show cumulative time, so their positions do not indicate when individual calls started.

![Original user prompts, stage durations and end-to-end time for 22 requests](assets/request-timeline.png)

### Stage breakdown

All times below are in milliseconds. Earlier Gemini calls exclude the final call. Other backend and client overhead are residuals. A blank cell means the timing was unavailable. Zero means no recorded time. Totals use unrounded values.

| ID | Prep | SQLite | Earlier Gemini | Search | Read | Final Gemini | Citation | Other backend | Client overhead | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 |  |  |  |  |  |  |  |  |  | 30151.0 |
| 02 | 3.5 | 12.5 | 6502.7 | 389.5 | 1.7 | 2544.6 | 1.5 | 149.4 | 5.2 | 9610.4 |
| 03 | 3.6 | 16.4 | 11743.1 | 343.9 | 2.7 | 3393.8 | 1.7 | 171.8 | 4.8 | 15681.7 |
| 04 | 36.5 | 36.4 | 13134.9 | 474.7 | 1.3 | 1017.2 | 1.3 | 37.3 | 2.4 | 14742.0 |
| 05 | 1.5 | 33.4 | 10575.3 | 231.8 | 3.5 | 1277.2 | 3.3 | 35.8 | 2.7 | 12164.6 |
| 06 |  |  |  |  |  |  |  |  |  | 130.6 |
| 07 |  |  |  |  |  |  |  |  |  | 137.3 |
| 08 | 3.7 | 12.9 | 926.5 | 108.3 | 0.0 | 3828.6 | 0.0 | 154.7 | 4.7 | 5039.3 |
| 09 | 1.2 | 32.8 | 5904.5 | 378.2 | 0.0 | 833.1 | 0.0 | 30.7 | 2.9 | 7183.4 |
| 10 | 3.4 | 4.0 | 12915.2 | 3410.7 | 6.1 | 838.6 | 5.0 | 254.1 | 13.6 | 17450.6 |
| 11 | 5.0 | 18.5 | 1400.4 | 0.0 | 11.7 | 905.9 | 4.1 | 219.4 | 12.4 | 2577.4 |
| 12 | 3.2 | 13.4 | 784.9 | 0.0 | 4.3 | 914.5 | 1.7 | 133.2 | 4.0 | 1859.2 |
| 13 | 37.9 | 39.4 | 10928.3 | 521.8 | 2.7 | 1863.4 | 1.3 | 31.8 | 2.3 | 13429.2 |
| 14 | 1.1 | 33.5 | 3874.8 | 367.6 | 4.3 | 959.1 | 2.3 | 33.4 | 2.2 | 5278.4 |
| 15 |  |  |  |  |  |  |  |  |  | 149.5 |
| 16 |  |  |  |  |  |  |  |  |  | 1869.4 |
| 17 | 4.2 | 13.6 | 996.3 | 0.0 | 4.6 | 1038.8 | 2.7 | 134.1 | 5.0 | 2199.2 |
| 18 | 34.9 | 31.5 | 2065.4 | 233.9 | 3.2 | 818.8 | 1.2 | 33.0 | 3.8 | 3225.7 |
| 19 | 1.2 | 34.1 | 3004.5 | 229.4 | 3.4 | 946.3 | 3.1 | 37.4 | 4.3 | 4263.9 |
| 20 | 1.3 | 35.6 | 756.9 | 107.4 | 0.0 | 850.6 | 0.0 | 30.1 | 4.3 | 1786.3 |
| 21 | 2.0 | 37.0 | 3728.5 | 119.7 | 2.2 | 716.8 | 0.0 | 28.1 | 3.0 | 4637.3 |
| 22 | 4.5 | 6.4 | 777.2 | 0.0 | 14.5 | 6427.8 | 4.3 | 269.6 | 11.6 | 7516.0 |

### End-to-end time by request

Time runs from submitting the question to receiving the final response or error. A completed turn can include a clarification or a report that no answer was found. The table excludes pauses between requests.

| ID | Run | User prompt | Result | Model calls | Tool calls | E2E (s) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 01 | second | What is the native resolution of the ViewSonic VP2768A? | Timeout |  |  | 30.151 |
| 02 | flash | What is the native resolution of the ViewSonic VP2768A? | OK | 4 | 3 | 9.610 |
| 03 | multi | What is the native resolution of the ViewSonic VP2768A? | OK | 5 | 4 | 15.682 |
| 04 | multi | What is its maximum USB-C power delivery in watts? | OK | 6 | 5 | 14.742 |
| 05 | multi | Compare the maximum USB-C charging power in watts for VG2456 and VG2456a. | OK | 6 | 5 | 12.165 |
| 06 | multi | What is the exact preset resolution of my monitor? | 429 |  |  | 0.131 |
| 07 | multi | What is the warranty period for my VP2768A? | 429 |  |  | 0.137 |
| 08 | remaining-live | What is the exact preset resolution of my monitor? | OK | 2 | 1 | 5.039 |
| 09 | remaining-live | What is the warranty period for my VP2768A? | OK | 4 | 3 | 7.183 |
| 10 | browser-initial | What is the native resolution of the ViewSonic VP2768A? | OK | 6 | 5 | 17.451 |
| 11 | browser | What is the native resolution of the ViewSonic VP2768A? | OK | 2 | 1 | 2.577 |
| 12 | with-hints | What is the native resolution of the ViewSonic VP2768A? | OK | 2 | 1 | 1.859 |
| 13 | with-hints | What is its maximum USB-C power delivery in watts? | OK | 6 | 5 | 13.429 |
| 14 | with-hints | Compare the maximum USB-C charging power in watts for VG2456 and VG2456a. | OK | 6 | 5 | 5.278 |
| 15 | with-hints | What is the exact preset resolution of my monitor? | 429 |  |  | 0.150 |
| 16 | with-hints | What is the warranty period for my VP2768A? | 429 |  |  | 1.869 |
| 17 | paced | What is the native resolution of the ViewSonic VP2768A? | OK | 2 | 1 | 2.199 |
| 18 | paced | What is its maximum USB-C power delivery in watts? | OK | 4 | 3 | 3.226 |
| 19 | paced | Compare the maximum USB-C charging power in watts for VG2456 and VG2456a. | OK | 5 | 4 | 4.264 |
| 20 | paced | What is the exact preset resolution of my monitor? | OK | 2 | 1 | 1.786 |
| 21 | paced | What is the warranty period for my VP2768A? | OK | 3 | 2 | 4.637 |
| 22 | default-browser | What is the native resolution of the ViewSonic VP2768A? | OK | 2 | 1 | 7.516 |
| | **Browser** | 3 requests | Completed | | | **27.544** |
| | **TestClient** | 14 requests | Completed | | | **101.101** |
| | **Errors** | 5 requests | Errors | | | **32.438** |
| | **All** | 22 requests | All outcomes | | | **161.082** |
