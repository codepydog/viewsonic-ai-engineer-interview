import asyncio
import json
import sqlite3
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

from agno.agent import Agent
from agno.db.base import SessionType
from agno.db.sqlite import SqliteDb
from agno.exceptions import ModelProviderError, OutputCheckError
from agno.models.google import Gemini
from agno.models.response import ModelResponse
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.session.agent import AgentSession
from agno.tools.workspace import Workspace
from pydantic import BaseModel
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from backend.agent.search import DocumentSearch
from backend.config import Settings
from backend.database import count_documents, get_source, model_paths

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


class Answer(BaseModel):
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


def _elapsed(start: float) -> float:
    return (perf_counter() - start) * 1000


class CallTrace:
    """Keep per-call timings even if the turn ends before Agno returns an answer."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    @contextmanager
    def measure(self, name: str) -> Iterator[dict[str, Any]]:
        call: dict[str, Any] = {"name": name, "start": perf_counter(), "state": "running"}
        self.calls.append(call)
        try:
            yield call
            if call["state"] == "running":
                call["state"] = "completed"
        except asyncio.CancelledError:
            call["state"] = "cancelled"
            raise
        except Exception:
            call["state"] = "failed"
            raise
        finally:
            call["ms"] = _elapsed(call["start"])

    def snapshot(self) -> list[dict[str, Any]]:
        return [
            {
                "name": c["name"],
                "state": c["state"],
                "ms": round(c.get("ms", _elapsed(c["start"])), 1),
            }
            for c in self.calls
        ]


class _Gemini(Gemini):
    """Record provider timings and errors before Agno converts them to run status."""

    metrics: dict[str, float]
    trace: CallTrace
    max_calls: int
    failure: str | None = None

    async def ainvoke(self, *args: Any, **kwargs: Any) -> ModelResponse:
        if self.metrics["model_calls"] >= self.max_calls:
            self.failure = "budget"
            raise AgentError(self.failure)
        self.metrics["model_calls"] += 1
        start = perf_counter()
        try:
            with self.trace.measure("gemini"):
                response = await super().ainvoke(*args, **kwargs)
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
            raise
        duration = _elapsed(start)
        self.metrics["model_ms"] += duration
        if not response.tool_calls:
            self.metrics["generation_ms"] = duration
        if usage := response.response_usage:
            self.metrics["input_tokens"] += usage.input_tokens or 0
            self.metrics["output_tokens"] += (usage.output_tokens or 0) + (
                usage.reasoning_tokens or 0
            )
            self.metrics["cached_tokens"] += usage.cache_read_tokens or 0
        return response


class _Turn:
    def __init__(self, settings: Settings, status: Callable[[str], None], trace: CallTrace):
        self.trace = trace
        self.settings = settings
        self.status = status
        self.metrics: dict[str, float] = defaultdict(float, tool_calls=0, read_ms=0, search_ms=0)
        self.reads: list[tuple[str, int, int]] = []
        self.failure: str | None = None
        self.looked_up = False

    async def track(
        self, function_name: str, function_call: Callable[..., Awaitable[str]], args: dict[str, Any]
    ) -> str:
        reading = function_name == "read_file"
        self.metrics["tool_calls"] += 1
        self.status("Reading the document…" if reading else "Searching documents…")
        with self.trace.measure(function_name) as call:
            return await self._run_tool(function_name, function_call, args, call)

    async def _run_tool(
        self,
        function_name: str,
        function_call: Callable[..., Awaitable[str]],
        args: dict[str, Any],
        call: dict[str, Any],
    ) -> str:
        reading = function_name == "read_file"
        if reading:
            path = args.get("path", "")
            first = max(1, int(args.get("start_line") or 1))
            last = max(first, int(args.get("end_line") or first + 119))
            if not path.endswith(".md"):
                call["state"] = "failed"
                self.failure = "search"
                return "Choose a Markdown file from list_files."
            args["encoding"] = "utf-8"
            args["start_line"] = first
            args["end_line"] = min(last, first + 119)
        elif function_name == "list_files" and ".." in (args.get("pattern") or ""):
            call["state"] = "failed"
            self.failure = "search"
            return "Use a filename pattern inside the document folder."
        start = perf_counter()
        result = await function_call(**args)
        self.metrics["read_ms" if reading else "search_ms"] += _elapsed(start)
        if result.startswith("Error"):
            call["state"] = "failed"
            self.failure = "search"
            return "Unable to access that document or directory. Check its name with list_files."
        if function_name == "list_files":
            result = json.dumps([entry["path"] for entry in json.loads(result)["files"]])
        if len(result) > 16000:
            call["state"] = "failed"
            self.failure = "budget"
            return "The result is too long. Request a smaller line range or narrow the search."
        if function_name == "search_content" or (reading and result):
            self.looked_up = True
        if reading and result:
            self.reads.append((path, first, first + result.count("\n")))
        return result

    def verify(self, run_output: RunOutput, session: AgentSession) -> None:
        self.status("Checking sources…")
        start = perf_counter()
        try:
            draft = Draft.model_validate(run_output.content)
            if draft.kind == "not_found" and (self.failure or not self.looked_up):
                self.failure = self.failure or "search"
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
            else:
                content = REPLIES[draft.kind]
        except (ValueError, OSError, sqlite3.Error) as exc:
            if isinstance(exc, sqlite3.Error):
                self.failure = "database"
            elif isinstance(exc, OSError):
                self.failure = "search"
            self.failure = self.failure or "invalid_citation"
            raise OutputCheckError(ERRORS[self.failure]) from exc
        self.metrics["citation_ms"] = _elapsed(start)
        run_output.content = Answer(content=content, sources=sources, metrics={})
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
    workspace = Workspace(root=settings.documents, allowed=["list", "read"], confirm=[])
    preflight = perf_counter()
    with _chat(settings) as db:
        if not count_documents(settings) or not settings.documents.is_dir():
            raise AgentError("search")
        session = db.get_session(session_id=session_id, runs_limit=1)
        if session is not None and (
            not isinstance(session, AgentSession) or session.user_id != user_id
        ):
            raise AgentError("database")
        paths = model_paths(settings, question)
        instructions = INSTRUCTIONS
        if paths:
            instructions += "\nCandidate paths for exact model matches: " + json.dumps(paths)
        turn.metrics["db_ms"] = _elapsed(preflight)
        agent = Agent(
            id="viewsonic",
            model=model,
            instructions=instructions,
            tools=[workspace, DocumentSearch(settings.documents).search_content],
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
                "updated_at": datetime.fromtimestamp(session.updated_at or 0, UTC).isoformat(),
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
