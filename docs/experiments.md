# Experiments

These results support the [architecture decisions](../ARCHITECTURE.md). The local collection contained 247 [ENERGY STAR records](documents.md) for ViewSonic displays, totaling 490,840 bytes of Markdown excluding the generated index. The original 22 timed requests used Agno Workspace for keyword search. The [clean checkout test](#clean-checkout-test) used GNU grep and a ten-turn history window. Its timings are separate from the original sample.

See the [benchmark instructions](../app/benchmarks/README.md) for the current test cases and commands. The browser traces and tool comparison were separate development experiments.

## English benchmark

**All five support questions passed. Discovery passed one of ten turns for a relevant clarification. No recommendation reached the user.** All 15 turns used Gemini 3.5 Flash-Lite and 247 local ENERGY STAR records. Each turn counts once, including timeouts and service failures. The [benchmark guide](../app/benchmarks/README.md) includes actual replies and commands.

| Test | Previous mixed-language run | Latest English run |
| --- | ---: | ---: |
| Support under the current rule | 3/5 | 5/5 |
| Support under the original rule | 2/5 | 4/5 |
| Discovery under the original criteria | 2/10 | 1/10 |

The [previous run](#product-discovery) used Traditional Chinese for D01–D06. Those prompts are now in English. The agent also dropped a language field and now uses a fixed English response when no evidence is found. Provider availability varied between runs. This comparison cannot isolate the effect of language or model capability.

**Scoring.** The original S04 check required “which” followed by “model”. It rejected “What is the exact model of your monitor?” and an earlier request beginning “Could you please specify”. After the run, I broadened the [text check](../app/benchmarks/cases/displays.json) to recognize common requests for a model number. I rescored the saved answers from both runs without calling Gemini again. Only S04 changed. All evidence checks and [discovery criteria](../app/benchmarks/cases/lifestyle.json) stayed the same.

### Outcomes by turn

| ID | Task | Result | Evidence |
| --- | --- | --- | --- |
| S01 | Native resolution | Pass | The VP2768A record lists 2560 × 1440. |
| S02 | USB-C follow-up | Pass | Retained the VP2768A and cited 90 W. |
| S03 | Similar model names | Pass | Cited 45 W for the VG2456 and 90 W for the VG2456a. |
| S04 | Unspecified monitor | Pass | Asked for the exact model. |
| S05 | Warranty | Pass | Reported no answer in the collection and supplied no citation. |
| D01 | Sharper gaming display | Timeout | Five listings and five searches left no tool call for a document read. |
| D02 | Smoother gameplay | HTTP 503 | Gemini failed after three listings. |
| D03 | One cable for a laptop | Timeout | Read one record before the ninth model call was interrupted. |
| D04 | Photo editing | Timeout | Read three records but did not finish the answer. |
| D05 | Built-in speakers | HTTP 503 | The service failed before a document read. |
| D06 | Bright café menu | Timeout | Read one signage record. The deadline interrupted a subsequent search. |
| D07 | Gaming and work | Pass | Asked about screen size, resolution and features. |
| D08 | RPGs at 27 inches | Rejected | Read lines 1–40 of the VP2756-2K record but cited lines 20–50. The range also exceeded the 30-line limit. |
| D09 | Add 65 W charging | HTTP 503 | Gemini failed before reading a document. The prior turn was missing from history. |
| D10 | Compare three options | Timeout | Read two records with incomplete history. No comparison reached the user. |

### Timing and usage

![Model and tool calls in chronological order for the English benchmark](assets/english-timeline.svg)

| Suite | Model calls | Tool calls | Input | Cached | Output | Prompt Cache Hit Rate | Total | Median | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Support | 18 | 14 | 59,867 | 16,119 | 1,428 | 26.92% | 23.74 s | 2.26 s | $0.01718 |
| Discovery | 71 | 62 | 540,325 | 274,035 | 4,119 | 50.72% | 212.26 s | 30.10 s | $0.09841 |
| All | 89 | 76 | 600,192 | 290,154 | 5,547 | 48.34% | 235.99 s | 9.27 s | $0.11558 |

The FastAPI test client measured each streamed response, including failures. Total and median times exclude the pauses of 25 seconds between support turns and 35 seconds between discovery turns. Both suites used minimal thinking, up to ten history turns, limits of ten tool calls and eleven model calls, a 30-second deadline and a five-second search timeout. Client times include overhead outside the agent deadline. No rate limit retries occurred.

Cached tokens are part of input. The hit rate is cached input divided by total reported input. Seven of 89 model calls returned no usage. The [cost estimates](../app/benchmarks/README.md#read-the-results) cover reported tokens only. Including failed turns, the estimated cost per passing turn was $0.00344 for support and $0.09841 for discovery. No cost per successful recommendation can be calculated.

**Next experiment.** Compare how soon the agent reads its first candidate with the current approach. Keep the time and call limits fixed and track both completion and evidence quality. In D01, a faster final model call alone would still have left the agent without a verified document.

### Would 60 seconds help?

Five discovery turns reached the 30 second deadline. I set `QA_TIMEOUT=60` for a separate replay of those questions, with the same model, documents and call limits. The plan included D07–D09 to restore the context for D10. The table uses the original IDs and server timings from the saved traces.

| Case | Outcome with a 60 s deadline | Time |
| --- | --- | ---: |
| D01 | Gemini returned HTTP 503 on the second model call. | 2.12 s |
| D03 | The agent used all ten tools without reading a file. Verification rejected three unread citations. | 17.81 s |
| D04 | HTTP 429 at the per-minute limit. After a 61 second wait, the retry hit the daily project quota. | 2.15 s and 6.26 s |
| D06–D10 | Stopped after the daily quota error. | No attempts |

None of the four attempts lasted beyond 30 seconds. The experiment cannot establish whether more time would help. The default stays at 30 seconds. A repeat should compare the same questions across both deadlines, with enough quota to finish, and count verified answers that arrive between 30 and 60 seconds.

The replay used 20 model calls and 16 tool calls. Reported usage covered 85,116 input tokens, including 33,479 cached (39.33%), and 1,238 output tokens. Three calls lacked usage. The estimated $0.01959 is separate from the main run.

## Product discovery

**Earlier mixed-language trial.** Can the agent help someone who knows what they need but has no model number? I kept the [original support checks](https://github.com/codepydog/viewsonic-ai-engineer-interview/blob/52d5245831e26e68d5bf0e2a628122a71a5982e1/app/benchmarks/cases/displays.json) and the [ten discovery criteria](https://github.com/codepydog/viewsonic-ai-engineer-interview/blob/52d5245831e26e68d5bf0e2a628122a71a5982e1/app/benchmarks/cases/lifestyle.json) unchanged. The first six discovery prompts were in Traditional Chinese for both runs and were translated into English afterward. The [original discovery trial](../app/benchmarks/lifestyle.md) returned no fully supported recommendation. This run also checks whether the agent can ask a useful follow-up.

**Method.** All cases used 247 records, Gemini 3.5 Flash-Lite, minimal thinking, ten history turns, a limit of ten tool calls and eleven model calls, a 30 second agent timeout and a five second grep timeout. The second run used FastAPI TestClient with a live key and separate temporary databases. I waited 25 seconds between support turns and 35 seconds between discovery turns. Both suites allowed one delayed retry on HTTP 429. The application itself does not retry. The earlier support sample used a browser and the earlier discovery sample used TestClient. Request mix, changing provider load and failures prevent a controlled speed comparison.

| Measure | Before | After |
| --- | ---: | ---: |
| Support, original automated checks | 5/5 | 2/5 |
| Discovery, original review criteria | 0/10 | 2/10 |
| Support median client time including errors | 12.23 s | 2.72 s |
| Discovery median client time including errors | 8.70 s | 12.86 s |
| Gemini calls, support / discovery | 18 / 74 | 13 / 90 |
| Discovery tool calls | 64 | 80 |

![Chronological model and document calls with previous and current end-to-end times for every question](assets/discovery-timeline.svg)

Each row represents one user turn. Blue includes the time waiting for Gemini to request tools. Green includes generation of the final draft, even if verification later rejected it. The total includes FastAPI, SQLite and verification. The [earlier support](#clean-checkout-test) and [discovery](../app/benchmarks/lifestyle.md) sections preserve the original attempts, including rate limits and replays.

| Case | Question | Outcome | What the evidence showed |
| --- | --- | --- | --- |
| S01 | Native resolution | Pass | VP2768A, 2560 × 1440. |
| S02 | Charging follow-up | Pass | Retained VP2768A and cited 90 W. |
| S03 | Similar model numbers | Service | HTTP 503 during the second model call. |
| S04 | Unspecified monitor | Pattern miss | Asked for the exact model. “Could you please specify” missed the unchanged `which.*model` check. |
| S05 | Warranty | Service | HTTP 503 before any tool call. |
| D01 | Sharper 27-inch display | Pass | Three cited 27-inch 4K options. No measured gaming speed was claimed. |
| D02 | Smooth gameplay | Incomplete | Asked about refresh rate, size and budget. Did not explain the absence of numeric refresh rates and response times. |
| D03 | Laptop with one cable | Rejected | A 31-line range exceeded the 30-line cap. The draft also assumed simultaneous video and data from charging support. |
| D04 | Photo editing | Unsupported | Two cited displays, but panel type and brightness did not prove color accuracy. No cited gamut evidence. |
| D05 | Streaming without speakers | Timeout | Seven tools, no document read. The eighth model call was interrupted. |
| D06 | Bright café menu | Timeout | Read one file. The ninth model call was interrupted. |
| D07 | Gaming and work | Pass | Asked which size, resolution and features mattered. |
| D08 | RPGs at 27 inches | Service | HTTP 503. The preference did not reach the saved conversation. |
| D09 | Add 65 W charging | Rejected | Searched but never read a source. The backend withheld the draft. |
| D10 | Compare three options | Incomplete | Asked for preferences again. No comparison or evidence. |

**Quality.** Eight turns returned a response. Independent review accepted three of five support turns including S04, and two of ten discovery turns. The original automated support score remains 2/5. All seven displayed passages matched the original text and URL. Of four factual answers, three were accurate and sufficiently supported. D04 attributed precise color reproduction to IPS alone. Of four clarifications, two met their task criteria (S04 and D07). D02 omitted a material data gap. D09 and D10 ran with incomplete history, so these results cannot isolate memory quality.

**Usage.** The 15 requests took 167.89 seconds in total excluding pauses. There were 103 Gemini attempts and 88 tool calls. Three HTTP 503 responses and two interrupted calls supplied no usage. The other 98 reported 795,423 input tokens including 424,438 cached, plus 7,465 output tokens including reasoning. No compaction or HTTP 429 occurred. At the [benchmark rates](../app/benchmarks/README.md#read-the-results) of $0.30 per million fresh input tokens, $0.03 cached and $2.50 output, reported usage totals $0.14269. Including work on failed turns, support cost $0.00485 per automated pass and discovery $0.06650 per reviewed pass. These estimates exclude unreported usage and do not represent a bill. Earlier failures lack comparable token records.

**What to try next.** Six discovery turns used all ten tool calls. D05 and D06 spent the 30 second budget before answering. I would compare search strategies that read a short list of candidates earlier, keeping the same limits. A second experiment should measure unsupported claims separately from exact quote matching. A larger tool budget would leave that problem unresolved.

**Reproducibility.** During review I tightened checks for paged negative results, preserved verified replies in history, moved file work off the event loop and reserved the last call for a reply. The support run began before those corrections. Discovery used the revised loop. The [runner](../app/benchmarks/README.md) links each attempt to a local trace. The table excludes separate checkout verification.

### Independent checkout verification

A separate reviewer cloned `a4c1bb8` with Git, built Docker Compose with an isolated volume and supplied the existing key outside the checkout. The service reported 247 documents. The reviewer replayed all five support cases over HTTP, waiting 20 seconds between turns.

Four of five passed the original automated checks. The remaining response asked for the correct missing model but again missed the wording pattern. All five met their intent on review and all four quotations matched their sources. The model comparison and warranty question both completed this time. These results do not replace the original run or establish a reliability rate.

The five turns took 2.63, 7.27, 2.41, 3.24 and 2.22 seconds respectively. The 13 calls reported 32,238 input tokens (1,856 cached) and 1,207 output tokens, about $0.01219 at the same rates.

### Prompt Cache Hit Rate

The rate is total cached input tokens divided by total input tokens. A call that reuses part of a prompt contributes only the reused tokens to the numerator. Five failed calls reported no usage and are excluded.

| Run | Cached input tokens | Total input tokens | Prompt Cache Hit Rate |
| --- | ---: | ---: | ---: |
| Support | 4,593 | 29,894 | 15.36% |
| Discovery | 419,845 | 765,529 | 54.84% |
| All 15 benchmark turns | 424,438 | 795,423 | 53.36% |
| Independent checkout | 1,856 | 32,238 | 5.76% |
| Both runs combined | 426,294 | 827,661 | 51.51% |

Discovery accounted for most of the input. Its higher reuse rate still left 345,684 uncached tokens, compared with 25,301 for support.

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

The earlier five questions used a three-turn window. Of 42,684 input tokens, 9,882 were cached (23.2%). All cached tokens came from one comparison question with five model calls. The follow-up recorded zero. These totals cannot isolate cache reuse across turns.

The agent keeps ten turns. Agno's automatic conversation summary would change which runs enter the prompt and add a model call. Instead the backend uses Agno's compressed tool content field. It estimates tokens as UTF-8 message bytes divided by three and starts compacting earlier search and listing pages in the active turn at 800,000 estimated tokens. This estimate excludes tool definitions and may vary by language. It preserves current reads and the most recent message even if they exceed the threshold.

The [offline test](../app/tests/unittest/backend/test_agent.py) forces the threshold down to one token, checks the next model input for the earlier laptop requirement and original power row, and reloads the verified card. This tests mechanics. It does not establish a quality gain at the default threshold.

**Proposed experiment.** Use the current ten-turn window as the baseline. Replay the same conversations with three and twenty turns, then with Agno’s token-based compaction replacing the fixed window. Keep the same read limits for this comparison. Keep the model, documents, instructions and time between turns fixed. Start each run in a new session and rotate the order of configurations across repeats.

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
