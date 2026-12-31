import asyncio
import json
import logging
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
from backend.api.schemas import Question
from backend.config import Settings
from backend.database import count_documents

router = APIRouter(prefix="/api")
log = logging.getLogger("uvicorn.error")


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
    if not request.app.state.ready or not settings.documents.is_dir():
        raise HTTPException(503, "The document collection is unavailable.")
    count = count_documents(settings)
    if not count:
        raise HTTPException(503, "The document collection is empty.")
    return count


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
    start = perf_counter()
    settings: Settings = request.app.state.settings
    await asyncio.to_thread(check_catalog, request)
    if (authorization := request.headers.get("authorization")) is not None:
        token = re.fullmatch(r"Bearer ([!-~]{1,512})", authorization, re.IGNORECASE)
        if not token:
            raise HTTPException(400, "Check the Gemini API key in Settings.")
        settings = settings.model_copy(update={"api_key": token[1]})
    if not settings.api_key:
        raise HTTPException(503, "Add a key in Settings or set GEMINI_API_KEY on the server.")
    session = str(question.session_id or uuid4())
    request_id = uuid4().hex

    async def events() -> AsyncIterator[str]:
        active: set[str] = request.app.state.active
        if session in active:
            yield event(
                "error",
                code="busy",
                message="Wait for the current reply before sending another question.",
            )
            return
        active.add(session)
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        trace = agent.CallTrace()

        def log_failure(code: str) -> None:
            log.warning(
                json.dumps(
                    {
                        "request_id": request_id,
                        "error": code,
                        "total_ms": round((perf_counter() - start) * 1000, 1),
                        "calls": trace.snapshot(),
                    }
                )
            )

        async def run() -> agent.Answer:
            try:
                async with asyncio.timeout(settings.timeout):
                    return await agent.ask(
                        question.question, session, user, settings, queue.put_nowait, trace
                    )
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(run())
        processing_ms = (perf_counter() - start) * 1000
        try:
            yield event("status", message="Checking your question…")
            while (message := await queue.get()) is not None:
                yield event("status", message=message)
            answer = await task
            metrics = {
                **answer.metrics,
                "request_ms": processing_ms,
                "total_ms": (perf_counter() - start) * 1000,
            }
            log.info(
                json.dumps(
                    {"request_id": request_id, "metrics": metrics, "calls": trace.snapshot()}
                )
            )
            yield event(
                "answer",
                session_id=session,
                content=answer.content,
                sources=[s.model_dump() for s in answer.sources],
                metrics=metrics,
            )
        except agent.AgentError as exc:
            log_failure(exc.code)
            yield event("error", code=exc.code, message=exc.message)
        except TimeoutError:
            log_failure("timeout")
            yield event("error", code="timeout", message="The request timed out. Please try again.")
        except sqlite3.Error, OSError:
            log_failure("database")
            yield event(
                "error", code="database", message="Local storage is unavailable. Please retry."
            )
        except Exception as exc:
            log.error(json.dumps({"request_id": request_id, "error": type(exc).__name__}))
            yield event(
                "error", code="internal", message="Could not complete the request. Please retry."
            )
        finally:
            active.discard(session)
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task

    stream = StreamingResponse(events(), media_type="application/x-ndjson")
    user = visitor(request, stream)
    if question.session_id and not await asyncio.to_thread(
        agent.owns_session, session, user, settings
    ):
        raise HTTPException(404, "Conversation not found.")
    return stream
