# 1. Problem Definition

System design starts with understanding the needs and goals of the people who will use the system. The assignment leaves the audience, problem and document source open. I chose ViewSonic product support because it gives the document search a practical test. Can a customer find out whether a monitor can charge a laptop and verify the wattage for that exact model?

With that in mind, I define the goal of this assignment as **helping users quickly find answers to product questions and verify them against the original documents** (similar to ViewSonic’s virtual assistant, [Finchy](https://www.viewsonic.com/jp/environmental-social-governance/service)).

**What counts as success?** Before choosing a model or retrieval method, I would define a benchmark around the questions users actually ask. A successful answer gives the correct fact for the right product and cites a passage the user can verify. If the model is ambiguous, the agent should ask for clarification. If the documents lack evidence, it should say so.

A shopper may have requirements but no model number. Success then means finding products that meet those requirements and explaining what the documents cannot confirm. The [benchmark](app/benchmarks/README.md) covers five support questions and ten discovery turns. These examples illustrate the method. A representative benchmark needs real customer questions and reviewed answers.

# 2. High-Level Architecture

The system has two paths. A local import prepares the documents. At question time, the agent searches that collection and the backend verifies the citations.

**Where does the information come from?** The intended sources are ViewSonic’s [manuals](https://manuals.viewsonic.com/), [FAQs](https://support.viewsonic.com/en/support/solutions) and [warranty policies](https://www.viewsonic.com/limited-warranties/). While redistribution permission is pending, the [local demo](docs/documents.md) uses 247 public ENERGY STAR records for ViewSonic displays. These records cover specifications such as charging power. They cannot establish warranty terms.

**Data ingestion.** The local pipeline starts with a [manual import](docs/documents.md). It converts and validates the files, then rebuilds the SQLite catalog from their metadata. The [AWS design](#62-proposed-aws-deployment) schedules the pipeline separately so questions never have to wait for a source refresh.

**How does a question become an answer?** FastAPI serves the React interface. The application runs locally in Docker and calls the external Gemini API. It uses `GEMINI_API_KEY` by default. A temporary key entered in Settings stays in tab memory and overrides the default for each request.

1. The user asks about a product. The backend checks SQLite for matching model numbers and uses [recent conversation history](#conversation-history) to interpret follow-up questions.
2. Gemini decides what to look up. The local Agno agent runs the requested tools and sends their results back to Gemini. The browser shows progress during the search.
3. Gemini returns a draft, cited line ranges and optional product paths. The backend checks that each range was read during this turn and that the file still matches its catalog digest. It extracts the passage from disk and the URL from SQLite.
4. The UI renders Markdown with a restricted set of elements. Only verified sources supply links. For product cards, the agent selects the products and the backend extracts up to five specifications from the cited rows. This keeps a generated value out of the card even if the model misinterprets a row in its prose.

If the answer depends on a missing model or region, the agent asks for it. If a search finds no supporting evidence, the agent tells the user what it could not find.

*The demo uses ENERGY STAR records. The same import path accepts authorized ViewSonic documents.*

![The manual ingestion pipeline prepares local files and documents.db. The agent uses chat.db for conversation history and calls Gemini for answers.](docs/assets/architecture.svg)

# 3. Design Decisions

## 3.1 Retrieval Method

A customer might ask “How much power can the VG2456a deliver?” or simply say “My monitor shows No Signal.” The first question points to a specific product. The second may require a general troubleshooting article, a follow-up question or both.

These are design estimates. I used a single retrieval step as the Vector RAG baseline. Other RAG designs can search repeatedly.

| Criterion | Full Context | Vector RAG | ✓ Agent + Search Tool |
| --- | --- | --- | --- |
| Input to Gemini | All documents | Top matching chunks | Selected documents or sections |
| Latency | Grows with input size | One search and one model call | Depends on tool calls |
| Input tokens | High | Usually low | Vary with reads and follow-ups |
| Update difficulty | Low | High | Low |
| Implementation and maintenance | Low | High | Medium |
| Search strategy | No separate search | Vector similarity | Adjusts to earlier results |

**Decision.** I chose **Agent + Search Tool** so the agent can read a known document directly or refine its search when information is missing. In the [five-question trial](docs/experiments.md#five-questions) using Agno Workspace, the agent distinguished the VG2456 (45 W) from the VG2456a (90 W), asked for an unspecified model and declined to infer warranty terms.

**Full Context** is the simplest to implement. Sending every manual adds cost and latency, risks exceeding the context window and introduces instructions for similar models that could lead to a wrong answer.

**Vector RAG** can find a symptom even when the customer uses different words from the manual. For this small collection, I would first check how often keyword searches miss relevant documents before adding chunking, embedding updates, index maintenance and retrieval tuning.

The trial evaluated only this retrieval strategy. After switching to GNU grep, I ran [offline search checks](docs/experiments.md#current-search-checks) and a [live browser test](docs/experiments.md#clean-checkout-test). To compare all three, I would measure first answer accuracy and total cost per correctly resolved question, including retries and follow-ups. Extra model calls may be worthwhile if they save the user another round of questions.

### Conversation history

A user may name a monitor once, ask about several features and then ask “Can it charge my laptop?” I increased the history window from three to ten turns to keep the model number available longer without sending the entire conversation. SQLite still stores the conversation separately.

| Context strategy | Tradeoff |
| --- | --- |
| Fixed history alone | Easy to reason about, but a turn can include several large tool results. |
| Automatic conversation summaries | Can retain older preferences but require model work and may omit exact numbers or quotes. |
| ✓ Selective compaction | Shortens old discovery pages without rewriting user messages, answers or document reads. It cannot shrink every prompt. |

Before each Gemini call, the agent estimates message size from UTF-8 bytes. At the configured threshold it replaces older list and search results with their counts and page offsets using Agno’s compressed message field. The original tool arguments remain available for another lookup. This adds no model calls. A [forced threshold test](docs/experiments.md#conversation-history) checks that an earlier requirement and fresh evidence survive.

### Search Tool

**Model lookup.** A search for `VP2768A` also finds `VP2768a-4K`. Since SQLite already stores model numbers, the backend supplies up to five exact matches as candidate paths. On the [same resolution question](docs/experiments.md#exact-model-lookup), this reduced model calls from six to two. The agent can still search if the suggested files lack evidence.

| Keyword search option | What mattered in this application |
| --- | --- |
| Agno Workspace | Easy to reuse, but skipped a 586 KiB file in the test. |
| ✓ GNU grep | Found the passage and ships with the Docker base image. |
| ripgrep | Also found the passage and would require an extra package. |

**Decision.** Both command line tools handled the large file. The [search comparison](docs/experiments.md#search-tools) gave me no reason to add another dependency. GNU grep identifies matching files. Python checks additional phrases in each candidate and returns matching lines in path order.

| How much to retrieve | Tradeoff |
| --- | --- |
| First ten files | Simple, but the [initial trial](app/benchmarks/lifestyle.md#search-coverage) found 15 qualifying monitors outside the first ten. |
| ✓ Progressive disclosure | The agent can list summaries, refine a shortlist, page through hits and read selected lines. Each extra lookup consumes part of the turn budget. |
| Product filters in SQL | Efficient for numerical comparisons, but every new specification needs a reliable mapping and consistent units. |

A page limits how much reaches the model at once. The next offset keeps later matches accessible. The agent can combine literal phrases in the same document and compare values itself. It may still miss a match within ten calls. I would revisit structured filters if exhaustive comparisons become a requirement. See [tool limits](docs/documents.md#search-limits).

In the [English benchmark](docs/experiments.md#english-benchmark), all five support questions passed. Only one of ten discovery turns passed, for asking a useful follow-up. Five turns timed out. In one case the agent spent all ten tool calls listing and searching without reading a source. I would test reading promising candidates earlier before raising the call limit.

## 3.2 Database

The [demo collection](docs/experiments.md) occupies about 0.49 MB. The original planning estimate was 6 to 10 MB for roughly 280 documents. The main storage question is how to keep each passage linked to the right model and source as documents change.

| Option | Best fit | Consideration for this project |
| --- | --- | --- |
| ✓ File system | Reading and replacing Markdown files | Easy to inspect, but filenames alone cannot identify every applicable model or source URL. |
| ✓ SQLite | Local catalogs and session storage | No database server to run. Writes to each database are serialized. |
| PostgreSQL | Shared data and concurrent writers | Useful when several application instances share chat history. A single local instance gains little from the extra service. |
| MongoDB | Queries over different product attributes | Refresh rate and projector brightness could need different fields. The current catalog uses the same fields even if the original files have different formats. |

**Decision.** I store Markdown files on disk and use SQLite for document metadata and chat history. The current search returned the expected file in [four offline checks](docs/experiments.md#current-search-checks). I would measure search latency on the full manuals before building a separate text index.

I use two SQLite files because the catalog can be rebuilt from the documents, while conversation history cannot. Keeping them separate lets me replace the catalog without touching `chat.db`.

To [update the collection](docs/documents.md), replace or remove the relevant files and restart the application. Startup rebuilds `documents.db` with model numbers, paths, source URLs and file digests. If a file changes after indexing, the backend rejects citations from that file until the catalog is rebuilt.

### Future Considerations

Assuming 30 KB per document, the following sizes are benchmark scenarios. They do not set migration thresholds.

| Documents | Estimated text size | Options to test |
| --- | --- | --- |
| 1,000 | 30 MB | Local files, SQLite and GNU grep |
| 10,000 | 300 MB | Compare GNU grep with SQLite FTS5 |
| 100,000 | 3 GB | Compare local copies with S3 and PostgreSQL full text search |
| 1,000,000 | 30 GB | Compare PostgreSQL with OpenSearch, keeping documents in S3 |

Run the same representative queries at each size under comparable load. Measure p95 search latency, throughput, CPU and memory usage. Keep the simplest design that meets the targets. The Search Tool can retain its interface during migration. Move the data, rebuild any indexes and verify search results and citations before switching.

## 3.3 Model

When I start developing an agent application, I usually try the most capable model first to understand what the application can achieve. Here, the main tasks are relatively simple. The agent needs to find a document, extract a fact and cite the right lines. I wanted to see how far a faster, less expensive model could go.

| Gemini candidate | Basis for the decision |
| --- | --- |
| Helium | My initial choice. Timeouts and a service error prevented a reliable answer during the first trial. |
| ✓ 3.5 Flash-Lite | Answered the same question correctly with a supporting passage and completed the follow-up evaluation. |
| 3.1 Flash-Lite | Cheaper per token, but untested on these questions. I kept the model with verified answers and citations for the demo. |
| Carbon and Neon | Higher token prices. I would try them on difficult cases where a smaller model makes reasoning errors. |

**Decision.** Start with **Gemini 3.5 Flash-Lite** and minimal thinking. The [initial trial](docs/experiments.md#model-trial) justified switching the default for this demo. It was too small to establish a general ranking. `GEMINI_MODEL` keeps the choice configurable.

The best way to balance cost and performance is to benchmark the actual use case. I would compare answer accuracy, citation accuracy and response time on the same questions, then choose the lowest cost per resolved question among the models that meet those targets. [Prices and output speeds](docs/experiments.md#model-reference) help narrow the candidates.

## 3.4 Framework

### Agent framework

The first question is whether to use a framework at all. A community can implement new techniques that the team can reuse. AI coding tools also reduce the effort of writing a small custom implementation. That matters when a framework change would require patching its source or waiting for a pull request review.

I considered the features this agent needs, community activity, the team's learning curve and how easily the team could change the search behavior.

| Option | Benefits | Tradeoffs |
| --- | --- | --- |
| [Google Gen AI SDK](https://github.com/googleapis/python-genai) | Direct control over tool use with few dependencies | The application must manage context compression and recovery from tool failures |
| ✓ [Agno](https://docs.agno.com/reference/agents/agent) | Lightweight setup with tool call limits and optional [tool result compression](https://docs.agno.com/compression/overview) | Customizing the agent loop depends on the hooks Agno exposes |
| [Pydantic AI](https://ai.pydantic.dev/) | Validates structured answers and citation fields | Agno already supported the response schema and SQLite sessions I needed, so switching offered little benefit |
| [LangChain](https://docs.langchain.com/oss/python/langchain/overview) | Offers reusable middleware and many integrations | A single model provider and a few local tools use little of its integration ecosystem |
| [LangGraph](https://github.com/langchain-ai/langgraph) | Explicit control over branching and workflow state | A custom graph adds little value for a single agent that searches and reads documents |
| [Google ADK](https://google.github.io/adk-docs/) | Integrates Gemini tools, sessions and evaluation | The team would need to learn its runner and session model for a short search loop |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | Supports workflows across multiple agents | This task requires no coordination between agents |
| [AgentScope](https://github.com/agentscope-ai/agentscope) | Supports message exchange between agents | Local document search needs only one agent and its tools |
| [Strands Agents](https://strandsagents.com/docs/user-guide/concepts/model-providers/gemini/) | Provides a simple agent loop with Python tools and Gemini support | I would need to verify how it handles session history and tool output limits |

**Decision.** I chose **Agno** for its built-in SQLite sessions, tool limits and active [community](https://github.com/agno-agi/agno/discussions). My previous experience with Agno also reduced the learning time for this prototype. Agno manages the conversation and tool loop. The [document tools](app/backend/agent/search.py) implement pagination and line selection independently of session storage.

### Web frameworks

| Choice | Why it fits | Alternatives considered |
| --- | --- | --- |
| ✓ FastAPI | Pydantic validates questions before the agent runs. An async endpoint streams progress while Gemini works. | Flask would need separate request validation. Django's admin and ORM add little when Agno already manages chat storage. |
| ✓ React | The same message component renders citations and product cards for live replies and restored chats. | Plain JavaScript would require more manual updates as chat state changes. Server-rendered templates would still need client-side code for progress updates and temporary keys. |

# 4. Failure Cases

A single question can involve several model calls and document searches. I considered what could go wrong at each step, when the agent should stop and how to help the user recover.

## 4.1 Failure Handling

For the five cases in the assignment, I considered whether the system could still give a reliable answer, how long the user would have to wait and what a retry would cost.

| Failure | Possible causes | Decision | Design rationale |
| --- | --- | --- | --- |
| Gemini is slow | Provider load, network delay or repeated searches | **Timeout + Streaming** | Bound the wait and show progress while the agent works. |
| Gemini is unavailable | Service outage or network interruption | **Fail Fast** | Explain the failure and let the user decide when to retry. |
| Gemini rate limit | Bursts of requests or multiple calls per question | **Fail Fast** | Avoid retrying while the shared quota is exhausted. |
| Database unavailable | Corrupt files, missing permissions or a full disk | **Fail Fast** | Preserve citation integrity and conversation continuity. |
| Invalid input | Malformed requests or missing product details | **Hybrid Validation** | Reject format errors early and clarify ambiguous questions in conversation. |

Fail Fast means stopping the current turn when a required service fails, telling the user what happened and leaving the decision to retry to the user.

### Gemini is slow

I chose to stream progress so users can see when the agent is searching, reading or checking sources. The UI shows the answer only after citation checks pass. If the turn times out, the UI keeps the question available for retry. An automatic retry could repeat the same slow search.

The 30-second deadline covers agent execution. The API checks the catalog and session ownership before starting that timer. A [successful lookup](docs/experiments.md#exact-model-lookup) took 17.45 seconds. I initially allowed extra time for variation. Five discovery turns later timed out, but the [60-second replay](docs/experiments.md#would-60-seconds-help) ended at the daily quota before any attempt ran longer than 30 seconds. The default remains provisional. The agent can make up to 10 tool calls and 11 model calls, allowing one final response after the last tool call. Each grep process has a five-second limit. I would tune these starting values using completion rates, timeout rates and the latency users are willing to accept.

#### Observability

To distinguish repeated searches from a slow Gemini call, I use [structured logs](app/backend/api/routes.py). Each request ID ties together the sequence, duration and status of [model and tool calls](app/backend/agent/agent.py), including calls interrupted by a timeout.

The console shows timings and status. A [private local trace](docs/development.md#request-traces) also captures visible model inputs and outputs, redacted tool arguments, page counts, token usage, verification and the final result or error.

Many short calls suggest reviewing the search strategy. One slow file read points to local storage. If one Gemini call dominates, I would check input size, network latency and provider errors before attributing the delay to provider load.

For a deployment with multiple instances, see [AWS monitoring](#aws-monitoring).

### Gemini is unavailable

During the [model trial](docs/experiments.md#model-trial), Gemini returned HTTP 503. The application tells the user the service is temporarily unavailable and suggests trying again later. I chose to let the user decide whether to wait or retry. The application neither repeats the search automatically nor switches to a different model.

### Gemini rate limit

In the [rate limit trial](docs/experiments.md#rate-limits), the first three questions required 17 model calls. The next two returned HTTP 429 and succeeded in a later quota window. The prototype stops on 429 and asks the user to try again later. An immediate retry can hit the same limit, and a queue adds waiting time. In production, I would use peak traffic, model calls per question and the frequency of 429 responses to estimate the quota needed. I would request an increase if the expected cost of serving that traffic fits the budget.

### Database unavailable

I considered continuing without chat history. A follow-up such as “Can it charge my laptop?” may depend entirely on a model number from an earlier turn. Without the document catalog, the backend also cannot verify citations. I chose to check both databases before calling Gemini and confirm the turn was saved before returning the answer. If either check fails, the user sees a storage error.

### Invalid input

The backend returns HTTP 422 for blank questions, questions over 2,000 characters or malformed session IDs. These checks need no model call. A question without a model number may still have a general answer, so the agent asks for the model or region only when the answer depends on it.

## 4.2 Pre-mortem

Beyond the five cases in the assignment, I considered risks common to agent systems, including unreliable answers, malicious instructions and excessive resource use. For product support, I would prioritize wrong models and outdated policies because even a genuine quote can make a misleading answer look credible.

| Risk | Current safeguard | Remaining risk or next step |
| --- | --- | --- |
| Wrong model attribution | SQLite suggests exact matches. The backend verifies that the agent read the cited lines, checks the file digest and extracts the original text. | A [simulated mismatch](docs/experiments.md#citation-check) passed with a genuine 90 W quote for the VG2456a attributed to the VG2456 (45 W). Test similar names and shared identifiers. Ask for the exact model when specifications conflict. |
| Prompt injection | Instructions treat documents as data. Tools can only list, search and read. Docker mounts documents read-only. | Test Agno’s [input guardrail](https://docs.agno.com/reference/hooks/prompt-injection-guardrail) on user messages and test malicious documents separately. Dedicated detection is off. |
| Infinite loop | Agno limits tool calls to 10. The backend caps model calls at 11 and agent execution at 30 seconds. | [Logs](#observability) show repeated arguments and call durations. Add repeated-call detection only if redundant searches become a problem. |
| Context overflow | The agent reads bounded ranges, receives up to ten previous turns and [compacts older search results](#conversation-history). | Compare token estimates with reported usage on larger collections. |
| Unexpected cost | Traces include usage reported before a failure and estimated costs. | Set spending alerts. A provider error can leave usage unknown. |
| Outdated documents | A [digest check](app/tests/unittest/backend/test_documents.py) detects changes to local files. | Check official sources on a schedule and alert on failed updates. |
| Tool failure | The backend [rejects a negative answer](app/tests/unittest/backend/test_agent.py) if no lookup succeeded or a tool reported an error. | Monitor lookup errors separately from searches that returned no matches. |

**Keeping documents current.** The [scheduled pipeline](#62-proposed-aws-deployment) would record the last successful check for each source, even when nothing changed. I would set shorter review intervals for warranty terms than for hardware specifications. If checks fail, alert the maintainer and withhold time-sensitive claims once the freshness limit expires.

# 5. Latency

The [latest English benchmark](docs/experiments.md#timing-and-usage) measured a median of **2.26 seconds** for five support questions and **30.10 seconds** for ten discovery turns, including failures. Five discovery turns timed out. Timings run from submission to the complete response or error, including work outside the 30-second agent deadline.

The chart below breaks down an earlier set of 22 live Gemini requests, recorded before the switch from Agno Workspace to GNU grep. Three ran in a browser and 19 used FastAPI TestClient.

![Elapsed time by activity for 22 requests, including one timeout and four HTTP 429 responses](docs/assets/request-timeline.png)

## 5.1 Observations

Gemini calls accounted for **92.7% of the total wait** across the 17 completed requests. For the five failed requests, I recorded only the total elapsed time. [Section 4.1](#41-failure-handling) covers the timeout and four rate limit errors.

Three browser requests asked for the native resolution of the VP2768A.

| Request | File lookup | Gemini calls | Final call | Total time |
| --- | --- | ---: | ---: | ---: |
| 10 | Agent located the file | 6 | 0.84 s | 17.45 s |
| 11 | SQLite supplied the path | 2 | 0.91 s | 2.58 s |
| 22 | Same as request 11 | 2 | 6.43 s | 7.52 s |

In [request 11](docs/experiments.md#request-latency), the first Gemini call selected the read tool (1.40 s), the tool read the file (12 ms) and the second call returned the answer (0.91 s). Setup, SQLite checks, citation verification and other client and backend work took the remaining 0.26 seconds.

The exact match let the agent skip four calls in both later runs. Most of the difference between those runs came from the final Gemini call.

## 5.2 Potential Improvements

To see how often users experience long waits, I would repeat the same questions under each configuration and compare median and p95 response times, answer and citation accuracy, and cost per resolved question.

| Option | What to test |
| --- | --- |
| Model selection | Compare Gemini models on direct lookups, follow-up questions and product comparisons. Check which models respond consistently across repeated runs. |
| Prompt caching | Prompt Cache Hit Rate was [48.34% in the English run](docs/experiments.md#timing-and-usage) and [53.36% in the earlier mixed-language run](docs/experiments.md#prompt-cache-hit-rate), measured by input tokens. Repeat identical prompts to isolate the effect on latency and input cost. |
| Response caching | Reuse verified answers only for identical, standalone questions. Invalidate cached answers when the source documents change. |

See [Experiments](docs/experiments.md#all-recorded-request-times) for the measurement method and individual timings.

# 6. Scalability

I designed the prototype to run locally so reviewers can try the application with a Gemini test account. In production, the service would need to handle concurrent questions, keep conversations and documents consistent across instances, and stay available within a budget.

For this analysis, 100 times the load means 100 times as many questions per minute with the same question mix and document collection.

## 6.1 Potential Bottlenecks

**The first likely limit is the shared Gemini quota.** The [test account](docs/experiments.md#rate-limits) allowed 15 calls per minute across all instances. The [latest English benchmark](docs/experiments.md#timing-and-usage) shows how much the question mix matters. Starting from one question per minute, a 100× increase would require the following model call rates.

| English benchmark workload | Observed Gemini calls | Calls per question | Estimated calls/min at 100 questions/min |
| --- | ---: | ---: | ---: |
| Support only | 18 over 5 turns | 3.60 | 360 |
| Support and discovery combined | 89 over 15 turns | 5.93 | ≈593 |

The [earlier paced support trial](docs/experiments.md#rate-limits) averaged 3.2 calls per question. The estimates above use the newer run and include calls made before failures. Successful throughput still needs a load test.

At 100 questions per minute, the combined run's mean duration of 15.73 seconds implies about 26 active requests on average if response times hold and quota is sufficient. A burst of 100 simultaneous questions would need more headroom. I would size the production quota using observed peak demand and cost per resolved question.

With sufficient quota, I would address conversation consistency before adding replicas. The current application prevents overlapping turns only within one process. Two replicas could answer the same conversation out of order.

| Component | Risk | Proposed change |
| --- | --- | --- |
| Backend | Requests queue when one instance reaches capacity. | Add application replicas as demand grows. |
| SQLite chat history | SQLite serializes writes, and replicas need a shared conversation history. | Share chat history and coordinate one active turn per conversation. |
| Document storage | Replicas may serve different document versions. | Deploy each release with a specific document snapshot. |
| Search tool | Concurrent file scans compete for CPU and disk access. | Keep local search unless load tests show that scans delay answers. |

## 6.2 Proposed AWS Deployment

I would reuse the container build and local search. The AWS version would load a document snapshot at startup, use PostgreSQL for shared conversations and package the importer as a separate task. Only the local prototype has been tested.

![Proposed AWS deployment with a scheduled ingestion pipeline, a load balancer, ECS tasks, shared chat history, local document snapshots and the external Gemini API.](docs/assets/aws-architecture.svg)

### Compute

The application serves interactive requests while a separate scheduled task imports documents. Both can run as containers.

| Option | Design consideration |
| --- | --- |
| ✓ Amazon ECS on AWS Fargate | Reuse the Docker image and scale tasks without managing a pool of hosts. Running tasks incur costs even when idle. |
| ECS on EC2 | Worth comparing for steady demand if savings justify managing host capacity and updates. |
| AWS Lambda | Suits intermittent traffic, but new execution environments would need to initialize the document collection. |
| Amazon EKS | A good fit for a team already running Kubernetes. This service has no Kubernetes dependency. |

An Application Load Balancer would route requests to healthy tasks. Each task would load the Gemini key from AWS Secrets Manager at startup.

### Database

Each task can rebuild the catalog, but a follow-up must see the same conversation regardless of which task handles it.

| Option | Design consideration |
| --- | --- |
| ✓ SQLite | Document catalog only. Each task can rebuild its read-only catalog from the same snapshot. |
| ✓ Amazon RDS for PostgreSQL | Chat history only. All tasks share one history and can use transactions to coordinate updates. |
| DynamoDB | Conditional writes can coordinate turns, but would require a different data model for the current SQL storage layer. |
| ElastiCache for Redis | Useful for temporary session data. A separate cache adds little until repeated reads become a bottleneck. |

Before calling Gemini, a task would claim the conversation in a short transaction. Overlapping requests would be rejected until the claim expires or the task releases it. When saving the answer, the task would verify its ownership token and release the claim in the same transaction. This prevents a late reply from overwriting a newer turn.

### Document Storage

Documents change less often than users read them. I would transfer files when deploying a new version so searches stay local.

| Option | Design consideration |
| --- | --- |
| ✓ Amazon S3 with local copies | The test collection is under 0.5 MB. Each task can keep a copy and run GNU grep locally. |
| S3 alone | Avoids local copies, but scanning remote objects would add network requests to searches. |
| Amazon EFS | Provides a shared filesystem, but file scans would depend on network I/O. |
| S3 with Amazon OpenSearch Service | Adds index maintenance. I would test it if snapshot distribution or local scans become too slow. |

[EventBridge Scheduler](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/scheduling_tasks.html) would start a separate Fargate task to check authorized sources, convert changes to Markdown and validate the snapshot before publishing it to S3. New tasks would download the release's snapshot and build their catalogs before accepting traffic. If validation fails, keep the previous version and apply the [freshness limits](#42-pre-mortem).

### Auto Scaling

In the [earlier latency study](#51-observations), Gemini calls accounted for 92.7% of total wait time across 17 completed requests. CPU usage can stay low while a task waits for Gemini.

| Primary metric | Design consideration |
| --- | --- |
| ✓ Concurrent requests per task | Counts active requests even while they wait for Gemini. Requires a custom metric. |
| CPU or memory utilization | Useful for detecting resource pressure, but may stay low while requests wait. |
| Requests per target | Measures incoming traffic but treats short and long requests alike. |

**Decision.** I would start with one [ECS Service Auto Scaling policy](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service-autoscaling-targettracking.html). Target tracking would adjust capacity based on average concurrent requests per task.

```text
Fargate tasks
      │
      ▼
CloudWatch
      ├── Capacity rejections → Monitoring only
      └── Average concurrency per task
                    │
                    ▼
          ECS target tracking
                    │
                    ▼
          Adjust desired task count
```

**1. Measure demand.** Every 10 seconds, each task would publish two metrics to CloudWatch using the same cluster and service dimensions, including zeros when idle.

| Metric | One-minute statistic | Purpose |
| --- | --- | --- |
| Active requests | Average across tasks and samples. Count each request from acceptance until completion, failure or disconnect. | Scale out and in |
| Capacity rejections | Sum of requests rejected because the receiving task had no free slots. Exclude Gemini throttling and other errors. | Monitor unmet demand |

**2. Set the scaling policy.** The following values illustrate the policy. I would load test a single task to find a concurrency target that meets the p95 latency goal, then test traffic bursts to tune the bounds and cooldowns. New tasks need time to load the document snapshot before serving requests.

| Parameter | Example value |
| --- | ---: |
| Minimum tasks | 2 |
| Maximum tasks | 20 |
| Target concurrent requests per task | 10 |
| Hard limit on concurrent requests per task | 20 |
| Scale-out cooldown | 60 seconds |
| Scale-in cooldown | 300 seconds |

**3. Scale the service.** ECS Service Auto Scaling manages the CloudWatch alarms and adjusts the desired task count within the configured bounds. The load balancer routes new requests to healthy tasks. The longer scale-in cooldown helps retain capacity between bursts.

| Concurrent requests across the service | Estimated tasks at steady load |
| ---: | ---: |
| 5 | 2 |
| 20 | 2 |
| 30 | 3 |
| 100 | 10 |
| 200 | 20 |

For a steady load, divide active requests by the target, round up and apply the task limits. Alarm timing, cooldowns and task startup can change the actual count.

The maximum task count limits compute spend. Adding tasks does not increase Gemini quota, so I would also use a shared rate limiter to cap model calls across all tasks.

**4. Handle traffic bursts.** New tasks take time to start and cannot take over requests already in progress. Setting the scaling target below the hard limit leaves room for bursts while capacity catches up.

| Option | Tradeoff for interactive chat |
| --- | --- |
| ✓ Load shedding | Protect active conversations and tell users immediately when the service is full. Some users must retry. |
| Bounded request queue | Absorb short bursts when slots free up quickly. Longer waits leave less time for Gemini and require cancellation when users disconnect. |
| Extra idle capacity | Handle sudden demand immediately at a higher running cost. |
| Predictive scaling | Prepare for recurring peaks once traffic history shows a reliable pattern. |

Because [response times vary](#51-observations), a queued user could wait several seconds before an agent even starts. I would initially follow the [fail-fast policy](#41-failure-handling). With two idle tasks capped at 20 requests each, an evenly split burst of 100 simultaneous questions would admit 40 and reject 60 if no slots opened during the burst.

* **Backend.** If no slot is available, return HTTP 503 with a `Retry-After` estimate before opening the response stream or calling Gemini. Do not enqueue the question or save it as a conversation turn.
* **Web UI.** Keep the question in the composer, explain that the service is busy and offer a manual retry after the suggested delay. Never resubmit automatically.
* **Monitoring.** Track capacity rejections and their share of incoming requests. At the cap, active counts alone cannot show how much demand exceeds capacity.

**When to revisit this design.** At sustained saturation, each task reports 20 active requests, twice the target of 10. Target tracking already has a signal to scale out. A brief spike may pass before the alarm fires. Rejections alone do not trigger scaling. I would keep one policy to simplify tuning and avoid reacting twice to the same burst. If load tests show that capacity repeatedly arrives too late, I would test step scaling. If slots usually free up quickly, I would test a short bounded queue instead.

### AWS Monitoring

With multiple tasks, I need to correlate application logs by request ID and distinguish local capacity limits from Gemini throttling.

| Option | Design consideration |
| --- | --- |
| ✓ Amazon CloudWatch | Centralize existing structured logs and alert on latency, throttling and failed document imports. |
| OpenTelemetry | Add instrumentation if requests span multiple services and become hard to trace. |
| Langfuse | Consider it for comparing model calls, tool use and cost across conversations. |
| Datadog | Combines infrastructure and application monitoring, but adds another paid service. |

## 6.3 Validation Plan

First measure the baseline request rate, then replay the same question mix at that rate and at 100 times that rate. Include sudden bursts. Track rejection rate, model throttling, database lock waits, search latency and p95 response time for admitted requests. If testing a queue, include time spent waiting.

[Diagram icons from AWS](https://aws.amazon.com/architecture/icons/)
