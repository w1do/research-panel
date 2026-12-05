# syntax=docker/dockerfile:1.7
# Контекст сборки — корень репозитория: docker build -f mcp-server/Dockerfile .
# research-panel ставится из ../backend (см. [tool.uv.sources]), поэтому
# backend обязателен в контексте.

FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    UV_NO_PROGRESS=1

WORKDIR /app/mcp-server

# Локальный path-источник research-panel нужен уже на слое зависимостей.
COPY backend/pyproject.toml backend/uv.lock /app/backend/
COPY mcp-server/pyproject.toml mcp-server/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --no-install-project

COPY backend/ /app/backend/
COPY mcp-server/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    VIRTUAL_ENV=/app/mcp-server/.venv \
    PATH="/app/mcp-server/.venv/bin:$PATH" \
    TZ=Europe/Moscow

RUN groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app/mcp-server

COPY --from=builder --chown=app:app /app/mcp-server/.venv /app/mcp-server/.venv

USER app

EXPOSE 8091

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, sys, urllib.request; port = os.environ.get('MCP_PORT', '8091'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3).status == 200 else 1)"]

CMD ["research-panel-mcp"]
