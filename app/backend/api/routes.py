import asyncio
import json
import re
import secrets
import sqlite3
from collections.abc import AsyncIterator
from contextlib import suppress
from hashlib import sha256
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from backend.agent import agent
from backend.agent.trace import CallTrace
from backend.api.schemas import Question
from backend.config import Settings
from backend.database import count_documents

router = APIRouter(prefix="/api")


def visitor(request: Request, response: Response) -> str:
    user = request.cookies.get("vs_visitor", "")
    if not re.fullmatch(r"[a-f0-9]{64}", user):
        user = secrets.token_hex(32)
        response.set_cookie(
            "vs_visitor",
            user,
            httponly=True,
            samesite="strict",
            max_age=30 * 86400,
            secure=request.url.scheme == "https",
        )
    response.headers["Cache-Control"] = "no-store"
    return sha256(user.encode()).hexdigest()


def check_catalog(request: Request) -> int:
    settings: Settings = request.app.state.settings
    if not request.app.state.ready:
        raise HTTPException(503, "The document collection is unavailable.")
    return count_documents(settings)


@router.get("/health")
def health(request: Request) -> dict[str, int | bool | str]:
    settings: Settings = request.app.state.settings
    return {
        "documents": check_catalog(request),
        "configured": bool(settings.api_key),
        "model": settings.model,
    }


@router.get("/sessions")
def sessions(request: Request, response: Response) -> list[dict[str, Any]]:
    return agent.list_sessions(visitor(request, response), request.app.state.settings)


@router.get("/sessions/{session_id}")
def history(session_id: UUID, request: Request, response: Response) -> dict[str, Any]:
    messages = agent.get_history(
        str(session_id), visitor(request, response), request.app.state.settings
    )
    if messages is None:
        raise HTTPException(404, "Conversation not found.")
    return {"id": str(session_id), "messages": messages}


def event(kind: str, **fields: Any) -> str:
    return json.dumps({"type": kind, **fields}) + "\n"


@router.post("/ask")
async def ask(question: Question, request: Request) -> StreamingResponse:
    session = str(question.session_id or uuid4())
    trace = CallTrace(question.question, session, request.headers.get("x-benchmark-case", ""))
    settings: Settings = request.app.state.settings
    server_key = settings.api_key

    async def events() -> AsyncIterator[str]:
        active: set[str] = request.app.state.active
        if session in active:
            trace.save(settings, error="busy", server_key=server_key)
            yield event(
                "error",
                code="busy",
                message="Wait for the current reply before sending another question.",
            )
            return
        active.add(session)
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        async def run() -> agent.Answer:
            try:
                return await agent.ask(
                    question.question, session, user, settings, queue.put_nowait, trace
                )
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(run())
        processing_ms = (perf_counter() - trace.start) * 1000
        error = "cancelled"
        answer = None
        try:
            yield event("status", message="Checking your question…")
            while (message := await queue.get()) is not None:
                yield event("status", message=message)
            answer = await task
            trace.metrics = {
                **answer.metrics,
                "request_ms": processing_ms,
                "total_ms": (perf_counter() - trace.start) * 1000,
            }
            result = event(
                "answer",
                session_id=session,
                **answer.model_dump(exclude={"metrics"}),
                metrics=trace.metrics,
            )
            error = ""
            yield result
        except agent.AgentError as exc:
            error = exc.code
            yield event("error", code=error, message=exc.message)
        except sqlite3.Error, OSError:
            error = "database"
            yield event("error", code=error, message="Local storage is unavailable. Please retry.")
        except Exception:
            error = "internal"
            yield event(
                "error", code=error, message="Could not complete the request. Please retry."
            )
        finally:
            active.discard(session)
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
            trace.save(settings, answer=answer, error=error or None, server_key=server_key)

    stream = StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Request-ID": trace.request_id}
    )
    user = visitor(request, stream)
    try:
        with trace.measure("preflight"):
            if (authorization := request.headers.get("authorization")) is not None:
                token = re.fullmatch(r"Bearer ([!-~]{1,512})", authorization, re.IGNORECASE)
                if not token:
                    raise HTTPException(400, "Check the Gemini API key in Settings.")
                settings = settings.model_copy(update={"api_key": token[1]})
            await asyncio.to_thread(check_catalog, request)
            if not settings.api_key:
                raise HTTPException(
                    503, "Add a key in Settings or set GEMINI_API_KEY on the server."
                )
            if question.session_id and not await asyncio.to_thread(
                agent.owns_session, session, user, settings
            ):
                raise HTTPException(404, "Conversation not found.")
    except HTTPException as exc:
        trace.save(settings, error=f"http_{exc.status_code}", server_key=server_key)
        exc.headers = {"X-Request-ID": trace.request_id}
        raise
    except (agent.AgentError, sqlite3.Error, OSError) as exc:
        trace.save(settings, error="database", server_key=server_key)
        raise HTTPException(
            503,
            "Local storage is unavailable. Please retry.",
            headers={"X-Request-ID": trace.request_id},
        ) from exc
    return stream
