# 1. Problem Definition

System design starts with understanding the needs and goals of the people who will use the system. The assignment leaves the target audience and the problem open, so the starting point was to look at the requirements in the context of ViewSonic’s business.

The goal is to help users quickly answer product questions and verify the answers against ViewSonic’s documentation (similar to ViewSonic’s virtual assistant, [Finchy](https://www.viewsonic.com/jp/environmental-social-governance/service)).

# 2. High-Level Architecture

To help users find and verify answers in one place, the system pairs a web interface with an agent that can search ViewSonic’s documentation.

**Data sources.** The target collection includes ViewSonic’s [product manuals](https://manuals.viewsonic.com/), [FAQs](https://support.viewsonic.com/en/support/solutions) and [warranty policies](https://www.viewsonic.com/limited-warranties/). Import authorized documents before deployment. Local Markdown files preserve the original text. SQLite maps each file to product models and the official source URL. The development evaluation used a separate set of 247 public [ENERGY STAR display records](https://data.energystar.gov/Active-Specifications/ENERGY-STAR-Certified-Displays/qbg3-d468) for ViewSonic products while redistribution permission is pending.

**Question flow.** The backend sends the question to Gemini with up to five candidate paths when a product identifier matches the SQLite catalog exactly. Gemini chooses which files to read or what to search for. The backend runs the tools locally and returns results to Gemini. The web interface displays the answer with original excerpts and source links. If the search finds no supporting evidence, the agent says so.

![The local agent searches ViewSonic documents and exchanges questions, tool results and answers with the external Gemini API.](docs/assets/architecture.png)

FastAPI serves the React interface and streams progress while Agno calls Gemini. The backend looks up each citation in `documents.db` and reads the quoted lines from disk. It sends the final answer only after checking the references. Agno saves conversation history separately in `chat.db` and includes up to three recent turns. Both databases are local SQLite files.

The backend reads `GEMINI_API_KEY` by default. For local testing, the browser can keep a temporary key in tab memory and send it in the authorization header of each question. The backend applies the override to that request only. The key stays out of the prompt and chat history.

# 3. Design Decisions

## 3.1 Retrieval Method

The table compares three designs for the same document collection. Vector RAG uses one search in this comparison. The tradeoffs are estimates.

| Criterion | Full Context | Vector RAG | Agent + Search Tool |
| --- | --- | --- | --- |
| Input to Gemini | All documents | Top matching chunks | Documents or sections selected on demand |
| Latency | Grows with input size | One search and one model call | Depends on tool calls |
| Input tokens | High | Usually low | Vary with reads and retries |
| Update difficulty | Low | High | Low |
| Implementation and maintenance | Low | High | Medium |
| Search strategy | None | One vector search | Adapts to results |

**Full Context** is the simplest option. Sending every manual with every question increases cost and latency and can exceed the context window. Even when everything fits, instructions for unrelated models can lead to incorrect answers.

**Vector RAG** reduces input size and can match symptoms even when users describe them differently from the manual. It adds work to split documents, maintain a vector index, tune retrieval and embed changed content.

**Decision.** Use **Agent + Search Tool**. A user might report “No Signal” without knowing the model. The agent can search general FAQs first and ask for the model only if the next step depends on it. A single lookup cannot adapt to what the first search reveals.

The agent can list files, search filenames and text by keyword, and read a document or a section. Ingestion preserves section headings so large manuals can be read selectively. Each read covers at most 120 lines. The backend limits tool results to 16,000 characters each and passes up to three recent turns to the agent.

Extra calls can increase latency and cost. To test whether more accurate first answers reduce the need for users to ask again, compare the designs on the same questions. Track first response accuracy and cost per resolved question. Divide total model cost, including retries and failed attempts, by the number of questions correctly resolved with evidence.

## 3.2 Database

This section compares four common storage options based on document volume, update frequency, search requirements and deployment complexity.

| Criterion | File System | SQLite | PostgreSQL | MongoDB |
| --- | --- | --- | --- | --- |
| Deployment complexity | Very low | Low | Medium | Medium |
| Maintenance effort | Very low | Low | Medium | Medium |
| Text search options | Agno Workspace, ripgrep | FTS5 | Full text search | Text index |
| Metadata | Managed by the application | Tables | Tables | Document fields |
| Concurrent reads | Yes | Yes | Yes | Yes |
| Concurrent writes | Application coordination | One writer | Multiple writers | Multiple writers |
| Separate service | No | No | Yes | Yes |

**File System** works well for small text collections. Folders make manuals easy to browse, and Agno Workspace searches them without an index. File paths alone make it difficult to track official sources and applicable models.

**SQLite** suits a local catalog with frequent reads and a single import process. It can filter documents by model and look up source URLs without a separate server. FTS5 remains an option if scanning files becomes too slow.

**PostgreSQL** suits multiple services that share a catalog and update it concurrently. Only the importer writes to this catalog, so running a database server adds little value.

**MongoDB** is useful when queries target different fields across product categories, such as monitor refresh rates and projector brightness. Adding PDFs or images alone would not change the choice. The current catalog needs only a few consistent fields.

**Decision.** Use the **local file system and SQLite**. For an estimated 280 documents totaling 6 to 10 MB, start with the read-only list, search and read operations in [Agno Workspace](https://docs.agno.com/tools/toolkits/local/workspace). This removes the need for a separate search executable. SQLite records each file’s path, applicable models, source URL and metadata. Rebuilding the catalog leaves chat history intact.

Workspace searches literal text and returns up to ten matching files in this application. The installed version skips files over 500 KiB during content search. The importer flags these files, which the agent can still discover by filename and read by line range. Test ripgrep if file size or search coverage becomes a problem.

### Future Considerations

Assuming 30 KB per document, the following sizes are benchmark scenarios. They do not set migration thresholds.

| Documents | Estimated text size | Options to test |
| --- | --- | --- |
| 1,000 | 30 MB | Local files, SQLite and Workspace |
| 10,000 | 300 MB | Compare ripgrep with SQLite FTS5 |
| 100,000 | 3 GB | Compare local copies with S3 and PostgreSQL full text search |
| 1,000,000 | 30 GB | Compare PostgreSQL with OpenSearch, keeping documents in S3 |

Run the same representative queries at each size under comparable load. Measure p95 search latency, throughput, CPU and memory usage. Keep the simplest design that meets the targets. The Search Tool can retain its interface during migration. Move the data, rebuild any indexes and verify search results and citations before switching.

## 3.3 Model

The assignment requires Gemini. The table compares eight [Gemini models](https://ai.google.dev/gemini-api/docs/models) for document Q&A and tool use.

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

Figures as of December 31, 2026. [Google’s standard API prices](https://ai.google.dev/gemini-api/docs/pricing) include thinking tokens in output. On January 1, 2027, Gemini 3.8 Flash and 3.6 Flash rates rise to $1.50 for input and $7.50 for output per million tokens.

Model links point to Artificial Analysis benchmarks. Thinking settings may vary. Output speed alone cannot predict how long a user waits for an answer.

### Decision

Benchmarking representative ViewSonic questions is the best way to find the right balance between performance and cost.

When I start developing an agent application, I typically use the most capable model first to see what the system can achieve. This task mainly involves finding documents, extracting facts and citing sources. I started with Helium and selected **Gemini 3.5 Flash-Lite** (`gemini-3.5-flash-lite`) with [minimal thinking](https://ai.google.dev/gemini-api/docs/thinking).

On a VP2768A resolution lookup, two Helium requests reached the 30 second deadline and another returned HTTP 503. Flash-Lite returned the correct resolution and passage in 9.61 seconds on its first attempt. This small trial reflects availability during testing. It does not establish a general speed or accuracy ranking. Helium remains selectable through `GEMINI_MODEL`. Carbon and Neon cost more per token without a demonstrated benefit for these lookups.

Compare the models on the same questions and documents. Measure answer accuracy, citation accuracy, end-to-end latency and cost per resolved question. Among models that meet the quality and latency targets, choose the one with the lowest cost per resolved question.

## 3.4 Framework

Using the Gemini SDK directly is a viable option. Framework communities implement new techniques that developers can reuse. AI coding tools make custom implementations easier, so a framework can become a constraint if a change requires maintaining a local patch or waiting indefinitely for a pull request review.

I consider features, community size and activity, fit for the use case, the time the team needs to learn each option and the effort required to customize and maintain it.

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
| [Strands Agents](https://strandsagents.com/docs/user-guide/concepts/model-providers/gemini/) | Provides a simple agent loop with Python tools and Gemini support | Adopting it would require evaluating its context management against the existing Agno assessment |

### Decision

I chose **Agno** because it covers the main requirements of this agent with little setup and has an active [community](https://github.com/agno-agi/agno/discussions). My prior evaluation of Agno reduces the learning time for this prototype. For a team deployment, I would also account for the time other developers need to learn, debug and maintain the agent.

# 4. Failure Cases

## 4.1 Failure Handling

| Failure | System behavior | User experience |
| --- | --- | --- |
| Slow Gemini response | Cancel the agent turn after 30 seconds, including tool calls. | Show progress, then a timeout message. Keep the question for retry. |
| Gemini unavailable | Stop on provider failure. Do not generate an answer locally. | Explain that the service is temporarily unavailable. |
| Gemini rate limited | Stop on HTTP 429. Avoid automatic retries that consume more quota. | Ask the user to try again later. |
| Database unavailable | Check the catalog and chat storage before calling Gemini. Reject inaccessible data. | Report a storage error and withhold the answer. |
| Invalid input | Reject empty questions, more than 2,000 characters or malformed session IDs with HTTP 422. | Explain how to correct the input. |

The API returns HTTP errors before streaming begins. During a stream it sends a final error event. The UI displays progress separately and only renders a completed answer. The initial limits are 10 tool calls, 11 model calls and 30 seconds per agent turn. Review them against real completion and timeout rates.

## 4.2 Pre-mortem

During development, a failed lookup could look like missing evidence, and a corrupt chat database could still trigger a paid model call. Both now have regression tests.

| Production risk | Prevention | Regression check |
| --- | --- | --- |
| A failed search is reported as “no answer found.” | Preserve errors across tool calls. Only report missing evidence after a lookup succeeds without errors. Otherwise show a search error. | [Agent tests](app/tests/unittest/test_agent.py) skip the lookup or combine a failed read and a successful search in either order. |
| A corrupt chat database hides history and wastes a model call. | Check the SQLite schema before reading sessions or calling Gemini. Stop the request on storage failure. | [API tests](app/tests/unittest/test_api.py) corrupt the database and verify HTTP 503 for history, a storage error for questions and zero model calls. |
| A plausible answer cites the wrong model or an outdated document. | Ask for missing model details. Accept only lines read during the current turn, check the file digest and extract the original text locally. | [Document tests](app/tests/unittest/test_documents.py) change the source after indexing. [Benchmark cases](app/benchmarks/cases/displays.json) check model facts and expected sources. |

Source checks establish where the text came from. A reviewer still needs to check that it supports the answer.

# 5. Latency

I asked “What is the native resolution of the ViewSonic VP2768A?” in a new browser conversation on December 31, 2026. The local Docker application used Gemini 3.5 Flash-Lite with minimal thinking and 247 display records. The answer matched the [VP2768A record](https://www.energystar.gov/productfinder/product/certified-displays/details/4511323) at 2560 × 1440 pixels. The browser received the completed response in **2.58 seconds**.

| Stage | Measured time (ms) |
| --- | ---: |
| Request preparation | 5.0 |
| SQLite checks and exact model lookup | 18.5 |
| Gemini selects a tool | 1,400.4 |
| Workspace keyword search | 0.0 |
| Read the matching file | 11.7 |
| Gemini generates the answer | 905.9 |
| Verify and extract the citation | 4.1 |
| Other backend work including Agno session handling | 219.4 |
| Browser and HTTP overhead | 12.4 |
| **Total** | **2,577.4** |

The browser timer ran from submitting the question to receiving the final response body. Backend timers use a monotonic clock. The two overhead rows are residuals. Generation is the final Gemini call, included in the 2,306.3 ms spent on the model. Tool durations can overlap for parallel requests. This turn used one tool.

**What changed.** In an earlier run of the same question, the agent searched or listed files four times before reading the source. That took 17.45 seconds and six model calls. Providing an exact model path from SQLite let the agent go straight to the file and finish in two calls. A repeat browser test took 7.52 seconds with the same two calls. All three answers were correct. These observations show why call count alone cannot predict latency.

**Next experiment.** Gemini accounted for about 89% of the measured time. Test sending a small, unambiguous matching document with the first request to save another round trip. Keep dynamic search for ambiguous questions and compare accuracy, latency and cost per resolved question before adopting it.

In a separate [five question evaluation](app/benchmarks/README.md#local-results), the agent answered three factual questions with the expected citations, asked for a missing model and reported missing warranty information. All five checks passed on the certification records. Manual and troubleshooting questions still need a separate evaluation.

# 6. Scalability

**At 100 times the request rate, Gemini quota is the first likely bottleneck on the tested account.** During a five-question trial the first three answers required 17 model calls in total. The provider returned HTTP 429 on the next two questions and reported a 15 requests per minute limit. Both questions succeeded in a later window. At two calls per question, that quota allows about seven complete questions per minute. More application instances share the same quota.

| Pressure | First change | When to change further |
| --- | --- | --- |
| More simultaneous questions | Request sufficient Gemini quota and cap in-flight calls across workers. Return a retry hint when capacity is full. | Add API replicas once measured queue time or CPU warrants it. |
| More chat writes | Move session storage to shared PostgreSQL before running multiple replicas. | Watch write latency, connection counts and lock waits. |
| More documents | Keep an immutable copy per worker while it fits. Benchmark indexed search against file scans. | Use shared object storage and a search index when copy time or search latency exceeds the target. |

**AWS deployment.** Route HTTPS through an Application Load Balancer to ECS Fargate tasks serving the UI and API. Keep the Gemini key in Secrets Manager. Use RDS for PostgreSQL for shared chat history. Publish versioned document snapshots to S3 and load a consistent snapshot and catalog per task. For larger collections, query OpenSearch for document IDs and read the cited versions from S3. These are proposed production changes. The submitted application runs locally.

To validate the forecast, replay a representative question mix at the baseline rate and at 100 times that rate. Measure provider throttling, model calls per question, queue time, SQLite write contention and search latency. No 100× load test was run.
