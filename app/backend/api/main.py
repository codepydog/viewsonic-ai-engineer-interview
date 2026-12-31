import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import yaml
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.agent.agent import AgentError
from backend.agent.trace import CallTrace
from backend.api.routes import router
from backend.config import APP_DIR, Settings
from backend.database import build_catalog

log = logging.getLogger("uvicorn.error")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = cfg
        app.state.active = set()
        app.state.ready = False
        try:
            total = build_catalog(cfg.documents, cfg.catalog_db)
            app.state.ready = True
            log.info("Indexed %d local documents", total)
        except (ValueError, OSError, sqlite3.Error, yaml.YAMLError) as exc:
            log.error("Check document import and storage: %s", exc)
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        headers = {}
        if request.url.path == "/api/ask":
            trace = CallTrace(case_id=request.headers.get("x-benchmark-case", ""))
            trace.save(cfg, error="invalid_input")
            headers["X-Request-ID"] = trace.request_id
        return JSONResponse(
            {"detail": "Enter a question of 1 to 2000 characters and a valid conversation ID."},
            status_code=422,
            headers=headers,
        )

    @app.exception_handler(AgentError)
    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        log.error("Storage failure: %s", type(exc).__name__)
        return JSONResponse(
            {"detail": "Local storage is unavailable. Please retry."}, status_code=503
        )

    app.include_router(router)
    assets = APP_DIR / "frontend/dist"
    if assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True))
    return app


app = create_app()
