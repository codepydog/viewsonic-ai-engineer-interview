"""Keep request payloads in local traces, never in console timing summaries."""

import asyncio
import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from typing import Any
from uuid import uuid4

from pydantic import BaseModel

from backend.config import Settings

log = logging.getLogger("uvicorn.error")
_PRIVATE = r"api[_ -]?key|authorization|password|passwd|cookie|secret|(?:access|refresh)[_ -]?token"
_HIDDEN = {"thought", "thought_signature", "thoughtSignature", "reasoning_content", "thinking"}
_ASSIGNMENT = re.compile(
    rf"""(?i)(?:{_PRIVATE}|\btoken)["']?\s*(?:[=:]|\bis\b)\s*"""
    r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;]+)"""
)
_TOKEN = re.compile(
    r"(?i)\b(?:(?:Bearer|Basic)\s+\S+|AIza[\w-]{25,}|AQ\.[\w.-]{20,}|sk-[\w-]{15,})"
)


def _redact(value: Any, secrets: set[str]) -> Any:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, dict):
        return {
            str(k): "[redacted]"
            if re.search(_PRIVATE, str(k), re.I) or str(k).lower() == "token"
            else _redact(v, secrets)
            for k, v in value.items()
            if k not in _HIDDEN and k not in secrets
        }
    if isinstance(value, list | tuple):
        return [_redact(item, secrets) for item in value]
    if isinstance(value, str | Path):
        value = str(value)
        # Tool arguments and model drafts can contain several layers of serialized JSON.
        if value.lstrip().startswith(("{", "[", '"')):
            try:
                decoded = json.loads(value)
            except ValueError:
                pass
            else:
                return json.dumps(_redact(decoded, secrets), ensure_ascii=False)
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[redacted]")
        return _ASSIGNMENT.sub("[redacted]", _TOKEN.sub("[redacted]", value))
    if isinstance(value, bool | int | float) or value is None:
        return value
    return "[unavailable]"


def cost_usd(metrics: dict[str, float], model: str) -> float | None:
    # Standard text rates on 2026-12-31 at https://ai.google.dev/gemini-api/docs/pricing
    rates = {"gemini-helium": (1.50, 0.075, 7.50), "gemini-3.5-flash-lite": (0.30, 0.03, 2.50)}
    if model not in rates or not metrics.get("input_tokens") or "output_tokens" not in metrics:
        return None
    input_price, cache_price, output_price = rates[model]
    cached = metrics.get("cached_tokens", 0)
    fresh = metrics["input_tokens"] - cached
    return (
        input_price * fresh + cache_price * cached + output_price * metrics["output_tokens"]
    ) / 1_000_000


def _now() -> str:
    return datetime.now(UTC).isoformat()


class CallTrace:
    """One turn, including partial work on failed or cancelled runs."""

    def __init__(self, prompt: str = "", session_id: str = "", case_id: str = "") -> None:
        self.start = perf_counter()
        self.started_at = _now()
        self.request_id = uuid4().hex
        self.session_id = session_id
        self.case_id = case_id
        self.prompt = prompt
        self.calls: list[dict[str, Any]] = []
        self.metrics: dict[str, float] = {}

    @contextmanager
    def measure(self, name: str) -> Iterator[dict[str, Any]]:
        start = perf_counter()
        call: dict[str, Any] = {
            "name": name,
            "state": "running",
            "started_at": _now(),
            "start_ms": (start - self.start) * 1000,
        }
        self.calls.append(call)
        try:
            yield call
            if call["state"] == "running":
                call["state"] = "completed"
        except asyncio.CancelledError:
            call["state"] = "cancelled"
            raise
        except Exception as exc:
            call["state"] = "failed"
            call["error_type"] = type(exc).__name__
            raise
        finally:
            call["ms"] = (perf_counter() - start) * 1000
            call["ended_at"] = _now()

    def snapshot(self) -> list[dict[str, Any]]:
        return [
            {
                "name": c["name"],
                "state": c["state"],
                "ms": round(c.get("ms", (perf_counter() - self.start) * 1000 - c["start_ms"]), 1),
            }
            for c in self.calls
            if c["name"] in {"gemini", "list_files", "search_content", "read_file"}
        ]

    def save(
        self,
        settings: Settings,
        *,
        error: str | None = None,
        answer: BaseModel | None = None,
        server_key: str = "",
    ) -> None:
        metrics = {**self.metrics, "total_ms": (perf_counter() - self.start) * 1000}
        summary = {"request_id": self.request_id, "metrics": metrics, "calls": self.snapshot()}
        if error:
            log.warning(json.dumps({**summary, "error": error, "total_ms": metrics["total_ms"]}))
        else:
            log.info(json.dumps(summary))
        record = {
            **summary,
            "session_id": self.session_id,
            "case_id": self.case_id,
            "started_at": self.started_at,
            "ended_at": _now(),
            "prompt": self.prompt,
            "model": settings.model,
            "settings": {
                "timeout": settings.timeout,
                "thinking_level": "minimal",
                "max_output_tokens": 2048,
                "tool_limit": settings.tool_limit,
                "model_limit": settings.tool_limit + 1,
                "context_budget": settings.context_budget,
                "history_runs": 10,
                "search_timeout": 5,
            },
            "calls": self.calls,
            "answer": answer,
            "error": error,
            "estimated_usd": cost_usd(metrics, settings.model),
        }
        try:
            folder = settings.trace_dir
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            safe = _redact(record, {settings.api_key, server_key})
            payload = json.dumps(safe, ensure_ascii=False)
            with NamedTemporaryFile("w", encoding="utf-8", dir=folder, delete=False) as tmp:
                tmp.write(payload)
            Path(tmp.name).replace(folder / f"{self.request_id}.json")
        except OSError, ValueError, TypeError, RecursionError:
            log.error("Failed to save local trace %s", self.request_id)
