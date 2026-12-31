FROM node:24-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /usr/local/bin/uv
WORKDIR /srv/app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM python:3.14-slim
WORKDIR /srv/app
ENV AGNO_TELEMETRY=false PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home assistant && mkdir /srv/data && chown assistant /srv/data
COPY --from=dependencies /srv/app/.venv ./.venv
COPY --from=ui /ui/dist ./frontend/dist
COPY backend/ ./backend/
USER assistant
EXPOSE 8000
CMD [".venv/bin/python", "-m", "uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
