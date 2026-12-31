import asyncio
import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from agno.agent import Agent
from agno.db.base import SessionType
from agno.db.sqlite import SqliteDb
from agno.exceptions import ModelProviderError, OutputCheckError
from agno.models.google import Gemini
from agno.models.message import Message
from agno.models.response import ModelResponse
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.session.agent import AgentSession
from pydantic import BaseModel, Field
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from backend.agent.search import DocumentSearch
from backend.agent.trace import CallTrace
from backend.config import Settings
from backend.database import get_source, model_paths

INSTRUCTIONS = Path(__file__).with_name("instructions.md").read_text(encoding="utf-8")
REPLIES = {
    "not_found": "I couldn't find an answer in the available ViewSonic documents.",
    "clarify_model": "Which ViewSonic model are you using?",
    "clarify_region": "Which country or region is this for?",
    "clarify_question": "Could you describe the issue or feature you need help with?",
}
ERRORS = {
    "timeout": "The request took too long. Please try again.",
    "rate_limited": "Gemini has reached its request limit. Please try again later.",
    "configuration": "Check the Gemini API key and model configuration.",
    "unavailable": "Gemini is temporarily unavailable. Please try again later.",
    "search": "The document search failed. Please try again.",
    "database": "The local database is unavailable. Please try again later.",
    "invalid_citation": "I couldn't verify the answer against the original documents. Please retry.",
    "budget": "The search reached its limit. Try a more specific question.",
}


class AgentError(Exception):
    def __init__(self, code: str):
        self.code = code
        self.message = ERRORS[code]
        super().__init__(self.message)


class Source(BaseModel):
    title: str
    url: str
    passage: str
    path: str


class Card(BaseModel):
    title: str
    url: str
    path: str
    specs: dict[str, str]


def product_cards(paths: list[str], sources: list[Source]) -> list[Card]:
    cards = []
    for path in dict.fromkeys(paths):
        cited = [source for source in sources if source.path == path]
        if not cited:
            raise ValueError("Recommendation without verified source")
        fields = {}
        for source in cited:
            for line in source.passage.splitlines():
                cells = [cell.strip() for cell in line.strip("|").split("|")]
                if (
                    line.startswith("|")
                    and len(cells) == 2
                    and cells[0]
                    not in {
                        "---",
                        "Specification",
                        "ENERGY STAR Unique ID",
                        "ENERGY STAR Partner",
                        "Brand Name",
                        "Model Name",
                        "Model Number",
                        "UPC",
                        "CB Model Identifier",
                    }
                ):
                    fields[cells[0]] = cells[1]
        # Only values from the verified spans may appear on the card.
        preferred = [
            "Screen Size (inches)",
            "Native Resolution (pixels)",
            "USB-C with Power Delivery Supported",
            "Maximum Power Delivery (W)",
            "Maximum Luminance (candelas per square meter)",
            "Model Features",
            "Panel Type",
        ]
        keys = list(dict.fromkeys([key for key in preferred if key in fields] + list(fields)))
        if not fields:
            continue
        cards.append(
            Card(
                title=cited[0].title,
                path=path,
                url=cited[0].url,
                specs={k: fields[k] for k in keys[:5]},
            )
        )
    return cards


class Answer(BaseModel):
    cards: list[Card] = Field(default_factory=list)
    content: str
    sources: list[Source]
    metrics: dict[str, float]


class Citation(BaseModel):
    path: str
    start_line: int
    end_line: int


class Draft(BaseModel):
    kind: Literal["answer", "not_found", "clarify_model", "clarify_region", "clarify_question"]
    content: str
    citations: list[Citation]
    recommended_paths: list[str] = Field(default_factory=list)
    language: str = "en"


def _elapsed(start: float) -> float:
    return (perf_counter() - start) * 1000


class _Gemini(Gemini):
    """Record provider timings and errors before Agno converts them to run status."""

    metrics: dict[str, float]
    trace: CallTrace
    max_calls: int
    context_budget: int

    def prepare(self, messages: list[Message]) -> list[dict[str, Any]]:
        # Agno's automatic conversation summary replaces the ten-run replay policy.
        # Use Agno's compressed tool content instead. Keep original reads and user turns.
        def visible(m: Message) -> dict[str, Any]:
            return {
                "role": m.role,
                "content": m.get_content(use_compressed_content=True),
                "tool": m.tool_name,
                "calls": [t.get("function") for t in m.tool_calls or []],
            }

        payload = [visible(m) for m in messages]
        size = len(json.dumps(payload, ensure_ascii=False).encode())
        if size >= self.context_budget * 3:
            for i, m in enumerate(messages[:-1]):
                if (
                    m.role != "tool"
                    or m.tool_name not in {"search_content", "list_files"}
                    or m.compressed_content
                    or not isinstance(m.content, str)
                ):
                    continue
                if len(m.content) < 200:
                    continue
                with self.trace.measure("compaction") as event:
                    before = len(m.content.encode())
                    page = json.loads(m.content)
                    m.compressed_content = json.dumps(
                        {
                            "matches_found": page["matches_found"],
                            "offset": page["offset"],
                            "next_offset": page["next_offset"],
                            "note": "Earlier page compacted. Repeat this search for details.",
                        }
                    )
                    payload[i] = visible(m)
                    size -= before - len(m.compressed_content)
                    event.update(
                        index=i,
                        tool=m.tool_name,
                        before_bytes=before,
                        after_bytes=len(m.compressed_content),
                    )
                    self.metrics["compactions"] += 1
                if size < self.context_budget * 3:
                    break
        return payload

    failure: str | None = None

    async def ainvoke(self, *args: Any, **kwargs: Any) -> ModelResponse:
        if self.metrics["model_calls"] >= self.max_calls:
            self.failure = "budget"
            raise AgentError(self.failure)
        self.metrics["model_calls"] += 1
        if (
            self.metrics["model_calls"] == self.max_calls
            or self.metrics["tool_calls"] >= self.max_calls - 1
        ):
            kwargs["tools"] = None
        payload = self.prepare(kwargs["messages"])
        kwargs["compress_tool_results"] = True
        start = perf_counter()
        try:
            with self.trace.measure("gemini") as call:
                call.update(
                    context_bytes=len(json.dumps(payload, ensure_ascii=False).encode()),
                    input=payload,
                    tools=kwargs.get("tools"),
                    schema=Draft.model_json_schema(),
                )
                response = await super().ainvoke(*args, **kwargs)
                call["output"] = {
                    "content": response.content,
                    "calls": [t.get("function") for t in response.tool_calls or []],
                }
        except ModelProviderError as exc:
            self.failure = {
                400: "configuration",
                401: "configuration",
                403: "configuration",
                404: "configuration",
                408: "timeout",
                429: "rate_limited",
                504: "timeout",
            }.get(exc.status_code, "unavailable")
            if "timeout" in type(exc.__cause__).__name__.lower():
                self.failure = "timeout"
            call["status_code"] = exc.status_code
            if delay := re.search(r"retry in ([0-9]+(?:[.][0-9]+)?)s", str(exc), re.I):
                call["retry_after_s"] = float(delay[1])
            raise
        duration = _elapsed(start)
        self.metrics["model_ms"] += duration
        if not response.tool_calls:
            self.metrics["generation_ms"] = duration
        if usage := response.response_usage:
            call["usage"] = {
                "input_tokens": usage.input_tokens or 0,
                "output_tokens": (usage.output_tokens or 0) + (usage.reasoning_tokens or 0),
                "cached_tokens": usage.cache_read_tokens or 0,
            }
            self.metrics["input_tokens"] += usage.input_tokens or 0
            self.metrics["output_tokens"] += (usage.output_tokens or 0) + (
                usage.reasoning_tokens or 0
            )
            self.metrics["cached_tokens"] += usage.cache_read_tokens or 0
        return response


def _async_tool(function: Callable[..., str]) -> Callable[..., Awaitable[str]]:
    @wraps(function)
    async def run(**kwargs: Any) -> str:
        return await asyncio.to_thread(function, **kwargs)

    return run


class _Turn:
    def __init__(self, settings: Settings, status: Callable[[str], None], trace: CallTrace):
        self.trace = trace
        self.settings = settings
        self.status = status
        self.metrics: dict[str, float] = defaultdict(float, tool_calls=0, read_ms=0, search_ms=0)
        trace.metrics = self.metrics
        self.reads: list[tuple[str, int, int]] = []
        self.failure: str | None = None
        self.looked_up = False
        self.coverage: dict[str, int] = {}

    async def track(
        self, function_name: str, function_call: Callable[..., Awaitable[str]], args: dict[str, Any]
    ) -> str:
        self.metrics["tool_calls"] += 1
        with self.trace.measure(function_name) as call:
            call["args"] = dict(args)
            if self.metrics["tool_calls"] > self.settings.tool_limit:
                self.failure = "budget"
                raise AgentError("budget")
            output = await self._run_tool(function_name, function_call, args, call)
            call["output"] = output
            return output

    async def _run_tool(
        self,
        function_name: str,
        function_call: Callable[..., Awaitable[str]],
        args: dict[str, Any],
        call: dict[str, Any],
    ) -> str:
        reading = function_name == "read_file"
        self.status("Reading the document…" if reading else "Searching documents…")
        start = perf_counter()
        result = await function_call(**args)
        self.metrics["read_ms" if reading else "search_ms"] += _elapsed(start)
        if result.startswith("Error"):
            call["state"] = "failed"
            call["error"] = result
            self.failure = "search"
            return "Unable to access that document or directory. Check its name with list_files."
        if function_name in {"list_files", "search_content"}:
            page = json.loads(result)
            call.update(
                {k: page.get(k) for k in ("matches_found", "returned", "next_offset", "truncated")}
            )
            if function_name == "search_content":
                key = json.dumps(
                    {
                        k: v
                        for k, v in args.items()
                        if k not in {"offset", "limit", "context_lines"}
                    },
                    sort_keys=True,
                )
                covered = self.coverage.get(key, 0)
                if page["offset"] <= covered:
                    self.coverage[key] = max(covered, page["offset"] + page["returned"])
                    if not page["truncated"]:
                        self.looked_up = True
        if reading and result:
            first = int(result.partition(":")[0])
            last = first + result.count("\n")
            call.update(path=args["path"], start_line=first, end_line=last)
            if not re.search(r" \[next_char_offset=\d+\]$", result):
                self.looked_up = True
                self.reads.append((args["path"], first + bool(args.get("char_offset")), last))
        return result

    def verify(self, run_output: RunOutput, session: AgentSession) -> None:
        with self.trace.measure("verify") as call:
            self._verify(run_output, session)
            call["output"] = run_output.content

    def _verify(self, run_output: RunOutput, session: AgentSession) -> None:
        self.status("Checking sources…")
        start = perf_counter()
        try:
            draft = Draft.model_validate(run_output.content)
            if draft.kind == "not_found" and (self.failure or not self.looked_up):
                self.failure = self.failure or "search"
                raise ValueError
            if draft.kind != "answer" and draft.citations:
                raise ValueError
            sources = []
            if draft.kind == "answer":
                self.failure = None
                content = draft.content.strip()
                if not content or not 1 <= len(draft.citations) <= 4:
                    raise ValueError
                for ref in draft.citations:
                    if not any(
                        path == ref.path and first <= ref.start_line <= ref.end_line <= last
                        for path, first, last in self.reads
                    ):
                        raise ValueError
                    source = get_source(self.settings, ref.path, ref.start_line, ref.end_line)
                    sources.append(Source.model_validate(source))
            elif draft.kind == "not_found":
                content = (
                    "在現有的 ViewSonic 文件中找不到相關資訊。"
                    if draft.language.startswith("zh")
                    else REPLIES["not_found"]
                )
            else:
                content = draft.content.strip() or REPLIES[draft.kind]
                if (
                    not content.endswith(("?", "\uff1f", "\u061f"))
                    or re.search(r"[.!]\s|[\u3002\uff01]", content)
                    or len(content) > 500
                    or "\n" in content
                ):
                    raise ValueError
            cards = product_cards(draft.recommended_paths, sources)
        except (ValueError, OSError, sqlite3.Error) as exc:
            if isinstance(exc, sqlite3.Error):
                self.failure = "database"
            elif isinstance(exc, OSError):
                self.failure = "search"
            self.failure = self.failure or "invalid_citation"
            raise OutputCheckError(ERRORS[self.failure]) from exc
        self.metrics["citation_ms"] = _elapsed(start)
        run_output.content = Answer(content=content, sources=sources, cards=cards, metrics={})
        # Agno replays messages separately from the object rendered in the UI.
        if draft.kind != "answer" and run_output.messages:
            for message in reversed(run_output.messages):
                if message.role == "assistant" and not message.tool_calls:
                    message.content = draft.model_copy(
                        update={"content": content}
                    ).model_dump_json()
                    break
        if run_output.input and session.session_data is not None:
            session.session_data.setdefault(
                "session_name", run_output.input.input_content_string()[:80]
            )


@contextmanager
def _chat(settings: Settings) -> Iterator[SqliteDb]:
    try:
        settings.chat_db.parent.mkdir(parents=True, exist_ok=True)
        # Agno may finish a cancelled run in the background. Release idle file handles.
        engine = create_engine(
            URL.create("sqlite", database=str(settings.chat_db)), poolclass=NullPool
        )
        db = SqliteDb(db_engine=engine)
        try:
            with engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA schema_version").scalar()
            yield db
        finally:
            db.db_engine.dispose()
    except (OSError, sqlite3.Error, SQLAlchemyError) as exc:
        raise AgentError("database") from exc


async def ask(
    question: str,
    session_id: str,
    user_id: str,
    settings: Settings,
    status: Callable[[str], None],
    trace: CallTrace | None = None,
) -> Answer:
    if not settings.api_key:
        raise AgentError("configuration")
    start = perf_counter()
    turn = _Turn(settings, status, trace or CallTrace())
    model = _Gemini(
        id=settings.model,
        api_key=settings.api_key,
        thinking_level="minimal",
        max_output_tokens=2048,
        retries=0,
        retry_with_guidance=False,
        client_params={"http_options": {"retry_options": {"attempts": 1}}},
    )
    model.metrics = turn.metrics
    model.trace = turn.trace
    model.max_calls = settings.tool_limit + 1
    model.context_budget = settings.context_budget
    search = DocumentSearch(settings.documents)
    preflight = perf_counter()
    with _chat(settings) as db:
        with turn.trace.measure("db_open"):
            session = db.get_session(session_id=session_id, runs_limit=1)
            if session is not None and (
                not isinstance(session, AgentSession) or session.user_id != user_id
            ):
                raise AgentError("database")
            paths = model_paths(settings, question)
            instructions = INSTRUCTIONS.replace("{tool_limit}", str(settings.tool_limit))
            if paths:
                instructions += "\nCandidate paths for exact model matches: " + json.dumps(paths)
        turn.metrics["db_ms"] = _elapsed(preflight)
        agent = Agent(
            id="viewsonic",
            model=model,
            instructions=instructions,
            tools=[
                _async_tool(f) for f in (search.list_files, search.search_content, search.read_file)
            ],
            tool_hooks=[turn.track],
            post_hooks=[turn.verify],
            tool_call_limit=settings.tool_limit,
            db=db,
            add_history_to_context=True,
            num_history_runs=10,
            store_tool_messages=False,
            output_schema=Draft,
            telemetry=False,
            retries=0,
        )
        try:
            async with asyncio.timeout(settings.timeout):
                result = await agent.arun(question, user_id=user_id, session_id=session_id)
        except TimeoutError as exc:
            raise AgentError("timeout") from exc
        finally:
            if model.client:
                await model.client.aio.aclose()
                model.client.close()
        if result.status != RunStatus.completed or not isinstance(result.content, Answer):
            raise AgentError(model.failure or turn.failure or "unavailable")
        check = perf_counter()
        with turn.trace.measure("db_confirm"):
            if not result.run_id or db.get_run(result.run_id, deserialize=False) is None:
                raise AgentError("database")
        turn.metrics["db_ms"] += _elapsed(check)
        turn.metrics["agent_ms"] = _elapsed(start)
        result.content.metrics = dict(turn.metrics)
        return result.content


def owns_session(session_id: str, user_id: str, settings: Settings) -> bool:
    with _chat(settings) as db:
        return db.get_session(session_id=session_id, user_id=user_id, runs_limit=1) is not None


def list_sessions(user_id: str, settings: Settings) -> list[dict[str, str]]:
    with _chat(settings) as db:
        sessions = db.get_sessions(
            session_type=SessionType.AGENT,
            user_id=user_id,
            include_runs=False,
            sort_by="updated_at",
            sort_order="desc",
        )
        return [
            {
                "id": session.session_id,
                "title": session.session_data["session_name"],
            }
            for session in sessions
            if isinstance(session, AgentSession)
            and session.session_data
            and session.session_data.get("session_name")
        ]


def get_history(session_id: str, user_id: str, settings: Settings) -> list[dict[str, Any]] | None:
    with _chat(settings) as db:
        session = db.get_session(session_id=session_id, user_id=user_id)
        if not isinstance(session, AgentSession):
            return None
        messages: list[dict[str, Any]] = []
        for run in session.runs or []:
            if run.status != RunStatus.completed or not run.input:
                continue
            answer = Answer.model_validate(run.content)
            messages.append(
                {"role": "user", "content": run.input.input_content_string(), "sources": []}
            )
            messages.append({"role": "assistant", **answer.model_dump(exclude={"metrics"})})
        return messages
