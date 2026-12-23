FROM python:3.13-slim AS runtime

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    APP_HOST=0.0.0.0 \
    APP_DEBUG=false \
    PATH="/app/.venv/bin:${PATH}"

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/src ./src
COPY backend/README.md backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY docs/raw_task/mock.json ./docs/raw_task/mock.json
RUN uv sync --frozen --no-dev

EXPOSE 8000
