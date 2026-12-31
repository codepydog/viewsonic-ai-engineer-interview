# 1. Problem Definition

System design starts with understanding the needs and goals of the people who will use the system. The assignment leaves the target audience and the problem open, so the starting point was to look at the requirements in the context of ViewSonic’s business.

The assignment allows public documents from any field. I believe ViewSonic’s own documentation makes the assignment more relevant to the company’s business. For example, a customer who wants to charge a laptop through a monitor needs to know how much power that model can deliver over USB-C. Citing the relevant specification lets the customer verify both the wattage and the model it applies to.

With that in mind, I define the goal of this assignment as **helping users quickly find answers to product questions and verify them against the original documents** (similar to ViewSonic’s virtual assistant, [Finchy](https://www.viewsonic.com/jp/environmental-social-governance/service)).

# 2. High-Level Architecture

A useful answer needs two things. It must apply to the right product, and the user must be able to check the original text.

**Where does the information come from?** The intended sources are ViewSonic’s [manuals](https://manuals.viewsonic.com/), [FAQs](https://support.viewsonic.com/en/support/solutions) and [warranty policies](https://www.viewsonic.com/limited-warranties/). While redistribution permission is pending, the [local demo](docs/documents.md) uses 247 public ENERGY STAR records for ViewSonic displays. These records cover specifications such as charging power. They cannot establish warranty terms.

**How does a question become an answer?** FastAPI serves the React interface. The application runs locally in Docker and calls the external Gemini API. It uses `GEMINI_API_KEY` by default. A temporary key entered in Settings stays in tab memory and overrides the default for each request.

1. The user asks about a product. The backend checks SQLite for matching model numbers and includes up to ten previous turns to interpret follow-up questions.
2. Gemini decides what to look up. The local Agno agent runs the requested tools and sends their results back to Gemini. The browser shows progress during the search.
3. Gemini returns a draft with file paths and line numbers. The backend checks the references, extracts the original passages from disk and attaches the source URLs from SQLite.

If the answer depends on a missing model or region, the agent asks for it. If a search finds no supporting evidence, the agent tells the user what it could not find.

![The local agent searches ViewSonic documents and exchanges questions, tool results and answers with the external Gemini API.](docs/assets/architecture.png)

# 3. Design Decisions

## 3.1 Retrieval Method

A customer might ask “How much power can the VG2456a deliver?” or simply say “My monitor shows No Signal.” The first question points to a specific product. The second may require a general troubleshooting article, a follow-up question or both.

These are design estimates. I used a single retrieval step as the Vector RAG baseline. Other RAG designs can search repeatedly.

| Criterion | Full Context | Vector RAG | Agent + Search Tool |
| --- | --- | --- | --- |
| Input to Gemini | All documents | Top matching chunks | Selected documents or sections |
| Latency | Grows with input size | One search and one model call | Depends on tool calls |
| Input tokens | High | Usually low | Vary with reads and retries |
| Update difficulty | Low | High | Low |
| Implementation and maintenance | Low | High | Medium |
| Search strategy | No separate search | Vector similarity | Adjusts to earlier results |

**Decision.** I chose **Agent + Search Tool** so the agent can read a known document directly or refine its search when information is missing. In the [trial with five questions](docs/experiments.md#five-questions), the agent distinguished the VG2456 (45 W) from the VG2456a (90 W), asked for an unspecified model and declined to infer warranty terms.

**Full Context** is the simplest to implement. Sending every manual adds cost and latency, risks exceeding the context window and introduces instructions for similar models that could lead to a wrong answer.

**Vector RAG** can find a symptom even when the customer uses different words from the manual. For this small collection, I would first check how often keyword searches miss relevant documents before adding chunking, embedding updates, index maintenance and retrieval tuning.

The trial evaluated only the chosen design. To compare all three, I would measure first answer accuracy and total cost per correctly resolved question, including retries and follow-ups. Extra model calls may be worthwhile if they save the user another round of questions.

### Conversation history

A user may name a monitor once, ask about several features and then ask “Can it charge my laptop?” I increased the history window from three to ten turns to keep the model number available longer without sending the entire conversation. SQLite still stores the conversation separately.

Ten turns is a starting point. Reusing a cached prompt prefix could reduce input costs, but the only follow-up in the [initial trial](docs/experiments.md#five-questions) recorded no cached tokens. I would [compare three, ten and twenty turns](docs/experiments.md#conversation-history) to see whether the extra context improves follow-up accuracy enough to justify its cost.

### Search Tool

**Model lookup.** A search for `VP2768A` also finds `VP2768a-4K`. Since SQLite already stores model numbers, the backend supplies up to five exact matches as candidate paths. On the [same resolution question](docs/experiments.md#exact-model-lookup), this reduced model calls from six to two. The agent can still search if the suggested files lack evidence.

| Keyword search option | What mattered in this application |
| --- | --- |
| Agno Workspace | Easy to reuse, but skipped a 586 KiB file in the test. |
| GNU grep | Found the passage and ships with the Docker base image. |
| ripgrep | Also found the passage and would require an extra package. |

**Decision.** I kept Agno Workspace for listing and reading files and chose **GNU grep** for content search. Both command line tools handled the large file. The [search comparison](docs/experiments.md#search-tools) gave me no reason to add another dependency.

The tool returns the first matching line from up to ten files. The agent can then read up to 120 lines around a match. This keeps large manuals searchable without sending an entire manual to Gemini.

## 3.2 Database

The [demo collection](docs/experiments.md) occupies about 0.49 MB. The original planning estimate was 6 to 10 MB for roughly 280 documents. The main storage question is how to keep each passage linked to the right model and source as documents change.

| Option | Best fit | Consideration for this project |
| --- | --- | --- |
| File system | Reading and replacing Markdown files | Easy to inspect, but filenames alone cannot identify every applicable model or source URL. |
| SQLite | Local catalogs and session storage | No database server to run. Writes to each database are serialized. |
| PostgreSQL | Shared data and concurrent writers | Useful when several application instances share chat history. A single local instance gains little from the extra service. |
| MongoDB | Queries over different product attributes | Refresh rate and projector brightness could need different fields. The current catalog uses the same fields even if the original files have different formats. |

**Decision.** Store text in the **file system** and metadata and chat history in **SQLite**. The current search returned the expected file in [four offline checks](docs/experiments.md#current-search-checks). I would measure search latency on the full manuals before building a separate text index.

To [update the collection](docs/documents.md), replace or remove the relevant files and restart the application. Startup rebuilds `documents.db` with model numbers, paths, source URLs and file digests. Chat history stays in `chat.db`. If a file changes after indexing, the backend rejects citations from that file until the catalog is rebuilt.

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
| 3.5 Flash-Lite | Answered the same question correctly with a supporting passage and completed the follow-up evaluation. |
| 3.1 Flash-Lite | Lower listed price. I would test it next to see whether it preserves answer and citation quality. |
| Carbon and Neon | Higher token prices. I would try them on difficult cases where a smaller model makes reasoning errors. |

**Decision.** Start with **Gemini 3.5 Flash-Lite** and minimal thinking. The [initial trial](docs/experiments.md#model-trial) justified switching the default for this demo. It was too small to establish a general ranking. `GEMINI_MODEL` keeps the choice configurable.

The best way to balance cost and performance is to benchmark the actual use case. I would compare answer accuracy, citation accuracy and response time on the same questions, then choose the lowest cost per resolved question among the models that meet those targets. [Prices and output speeds](docs/experiments.md#model-reference) help narrow the candidates.

## 3.4 Framework

The first question is whether to use a framework at all. A community can implement new techniques that the team can reuse. AI coding tools also reduce the effort of writing a small custom implementation. That matters when a framework change would require patching its source or waiting for a pull request review.

I considered the features this agent needs, community activity, the team's learning curve and how easily the team could change the search behavior.

| Option | Benefits | Tradeoffs |
| --- | --- | --- |
| [Google Gen AI SDK](https://github.com/googleapis/python-genai) | Direct control over tool use with few dependencies | The application must manage context compression and recovery from tool failures |
| **[Agno](https://docs.agno.com/reference/agents/agent)** | Lightweight setup with tool call limits and optional [tool result compression](https://docs.agno.com/compression/overview) | Customizing the agent loop depends on the hooks Agno exposes |
| [Pydantic AI](https://ai.pydantic.dev/) | Validates structured answers and citation fields | Validating the format still leaves the application responsible for checking quotes against the source |
| [LangChain](https://docs.langchain.com/oss/python/langchain/overview) | Offers reusable middleware and many integrations | A single model provider and a few local tools use little of its integration ecosystem |
| [LangGraph](https://github.com/langchain-ai/langgraph) | Explicit control over branching and workflow state | A custom graph adds little value for a single agent that searches and reads documents |
| [Google ADK](https://google.github.io/adk-docs/) | Integrates Gemini tools, sessions and evaluation | The team would need to learn its runner and session model for a short search loop |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | Supports workflows across multiple agents | This task requires no coordination between agents |
| [AgentScope](https://github.com/agentscope-ai/agentscope) | Supports message exchange between agents | Local document search needs only one agent and its tools |
| [Strands Agents](https://strandsagents.com/docs/user-guide/concepts/model-providers/gemini/) | Provides a simple agent loop with Python tools and Gemini support | I would need to verify how it handles session history and tool output limits |

**Decision.** I chose **Agno** for its built-in SQLite sessions, tool limits and active [community](https://github.com/agno-agi/agno/discussions). My previous experience with Agno also reduced the learning time for this prototype. When Workspace skipped a large file, I could [replace just the search function](app/backend/agent/search.py) without changing the file reader, session handling or citation checks.

# 4. Failure Cases

## 4.1 Failure Handling

The user needs to know whether to clarify the question, retry later or look for another source. The API returns an HTTP error before streaming starts or a final error event once streaming has begun. The UI shows progress while it waits and displays a factual answer only after citation checks pass.

| Failure | System behavior | What the user sees |
| --- | --- | --- |
| Slow Gemini response | Stop the agent turn at the configured deadline, initially 30 seconds. | A timeout message and the question available to retry. |
| Gemini unavailable | Stop the turn on provider failure. | A temporary service error. |
| Gemini rate limited | Stop on HTTP 429 to avoid spending more quota on automatic retries. | A request to try again later. |
| Database unavailable | Check the catalog and chat storage before calling Gemini. Verify the saved turn before returning the answer. | A storage error if either check fails. |
| Invalid input | Reject blank questions, more than 2,000 characters or malformed session IDs with HTTP 422. | Guidance on valid input. |

The defaults allow 10 tool calls and 11 model calls per turn. Each grep process has a five second timeout. These limits bound repeated searches and waiting time. I would tune them using completion rates, timeout rates and the latency of successful requests. The 30 second deadline is a starting point.

## 4.2 Pre-mortem

Based on the [provider trials](docs/experiments.md#rate-limits), I would monitor throttling and timeouts first. A user can retry a visible error. A plausible answer about the wrong model is harder to catch.

| Risk | Prevention and evidence |
| --- | --- |
| Several users exhaust the shared quota | Track calls per question and HTTP 429 responses. At higher traffic, limit concurrent requests across workers as described in [Section 6](#6-scalability). |
| A failed search looks like missing evidence | Allow a “not found” response only after a successful search or read without a tool error. [Agent tests](app/tests/unittest/test_agent.py) cover failed reads mixed with successful searches. |
| A corrupt chat database causes a paid call without conversation history | Check storage before calling Gemini. [API tests](app/tests/unittest/test_api.py) verify that a corrupt database triggers zero model calls. |
| A correct quote refers to a different model or file version | Ask for missing details and check the model against the [expected source](app/benchmarks/cases/displays.json) during evaluation. At runtime, accept only lines read this turn and reject a [changed file](app/tests/unittest/test_documents.py). |

These checks establish which local text the agent read. They cannot establish that the passage supports every claim or that the publisher has not released a newer version.

# 5. Latency

The browser received the VP2768A resolution and its source in **2.58 seconds** in one measured request. Gemini spent 1.40 seconds choosing a tool and 0.91 seconds generating the answer. Reading the file took 12 ms. The [stage timings](docs/experiments.md#request-latency) put about 89% of the wait in the two Gemini calls.

An [earlier run](docs/experiments.md#exact-model-lookup) needed six model calls. Supplying the matching file path reduced that to two, but another two-call run took 7.52 seconds. I would measure repeated requests before setting a latency target.

The next experiment would send a short document with the first request when exactly one model and document match. This could save a model call at the cost of extra input tokens. I would keep dynamic search for ambiguous questions and compare latency, citation accuracy and cost per resolved question.

# 6. Scalability

**What breaks first at 100 times the load?** The first likely limit is Gemini quota. The test account allowed 15 calls per minute. At [3.2 calls per turn](docs/experiments.md#rate-limits), that leaves room for about five turns per minute across all instances.

Assuming enough Gemini quota, I would address shared conversation state first. SQLite serializes chat writes, and the current check for overlapping turns only works within one process. Two replicas could answer the same conversation out of order.

## Proposed AWS deployment

| Local component | AWS design | Reason |
| --- | --- | --- |
| One Docker container | Application Load Balancer and Amazon ECS on AWS Fargate | Reuse the application image and route requests across tasks as demand increases. |
| SQLite chat history | Amazon RDS for PostgreSQL | Share history and coordinate one active turn per conversation across tasks. |
| Mounted documents and SQLite catalog | Versioned snapshots in Amazon S3, local files and catalog per task | Keep the existing search tool and avoid downloading files on each question. |
| Local Gemini key | AWS Secrets Manager | Supply the service key to tasks without packaging it in the image. |

![Proposed AWS deployment with a load balancer, ECS tasks, shared chat history, local document snapshots and the external Gemini API.](docs/assets/aws-architecture.svg)

Each task loads the same document release at startup and builds its local catalog before accepting traffic. If snapshot distribution or file scans become too slow, I would test Amazon OpenSearch Service for finding document IDs and read the corresponding versions from S3.

**Validation plan.** Replay the same question mix at the measured baseline request rate and at 100 times that rate. Track queue time, model throttling, database lock waits, search latency and p95 response time. These are proposed changes. The application has only been tested locally.

[Diagram icons from AWS](https://aws.amazon.com/architecture/icons/)
