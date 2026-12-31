# Everyday recommendations

This trial used Gemini 3.5 Flash-Lite, the local FastAPI test client and 247 ENERGY STAR records. The [original questions and review criteria](https://github.com/codepydog/viewsonic-ai-engineer-interview/blob/52d5245831e26e68d5bf0e2a628122a71a5982e1/app/benchmarks/cases/lifestyle.json) allow multiple valid recommendations. Times exclude pauses. Each independent question ran in a new chat.

## Independent questions

| Scenario | Observed response | Time (s) |
| --- | --- | ---: |
| Black Myth: Wukong on a sharper 27-inch display | Asked for more detail without addressing size or resolution. | 2.51 |
| Smoother gameplay in Valorant | Reached the search limit. The collection lacks numeric refresh rates and response times. | 11.17 |
| One cable for a laptop | Recommended the VG2456a. The citation supports 90 W charging but does not establish simultaneous video and data transfer. | 8.67 |
| Photo editing in Photoshop | Reached the search limit before recommending a display. | 8.72 |
| Netflix without external speakers | Asked for more detail without addressing speakers. | 1.52 |
| A bright menu display for a café | Asked for more detail without addressing brightness. | 5.89 |

The three clarification responses used the same generic English question. Both searches that reached the limit used 10 tool calls and 11 model calls. The [VG2456a record](../../documents/certifications/VG2456a-2378336.md) matched the cited URL and text. The unsupported compatibility claim shows why citation matching alone is insufficient.

## Four-turn conversation

The first attempt hit HTTP 429 on the laptop question after 4.97 s. A second run resumed there with 45 s pauses and hit the same limit on the RPG follow-up after 23.30 s. Gemini reported a project limit of 15 model requests per minute. These attempts are excluded from the individual timings above.

With 62 s pauses, the assistant asked which model the shopper already owned. The RPG follow-up timed out after 30.12 s, and the original runner skipped the remaining two turns. The revised runner continues manual cases using the last available session and marks incomplete history. Automatic scoring still skips dependent turns after a failure.

The final replay used 61 s pauses and the same account. All four prompts reached the API without HTTP 429.

| Turn | Result | Time (s) |
| --- | --- | ---: |
| Gaming and home office | Asked which model the shopper owned. | 6.37 |
| RPGs and 27 inches | Reached the search limit. | 17.98 |
| Add 65 W USB-C charging | Reached the search limit with incomplete history. | 16.31 |
| Compare three options | Reached the search limit with incomplete history. | 16.72 |

Across the six independent results and the final replay, five turns reached the search limit, four requested clarification and one recommended a product with an unsupported claim. None fully met its review criterion. The last two turns show failure recovery, not a clean test of context retention.

## Search coverage

An independent scan found 15 distinct monitors with a 27-inch screen, USB-C Power Delivery and at least 65 W of output. A literal search for `Screen Size (inches) | 27` matched 44 records. None of the first ten files returned by the search tool met all three conditions. This probe illustrates a retrieval limitation. It does not identify the exact queries used by Gemini.
