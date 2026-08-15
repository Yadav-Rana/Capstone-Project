# Backend image - uv-managed, mirrors local dev exactly (same uv.lock).
# Build/run via the root docker-compose.yml; secrets come from the root .env
# at RUN time (env_file) and are never baked into the image.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

# Dependency layer first: rebuilds only when the lockfile changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8000

# Linux: default event loop is fine (app/winloop.py is a Windows-only shim).
# Migrations are a deliberate one-off, never an image side effect:
#   docker compose run --rm backend uv run --no-sync alembic upgrade head
CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
