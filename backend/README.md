# Sehat Sathi Backend — Getting Started

FastAPI + SQLAlchemy 2.0 (async, psycopg3) + Alembic on **Neon Postgres**,
built against the vlm extraction contract (`vlm/contract/schema.json`) — the
DB stores what the contract guarantees, never an engine-specific shape.

## Configuration

One global gitignored **`.env` at the repo root** is the single source of
truth (`backend/.env` can override locally, optional):

- `APP_ENV` — `dev` (default) or `prod`, selects the database
- `DB_URL` — prod branch, **direct** Neon endpoint (use for migrations)
- `DB_URL_DEV` — dev branch, **pooled** endpoint (PgBouncer; the engine
  disables prepared statements automatically when it sees `-pooler`)

Identity is **Neon Auth** (managed `neon_auth` schema — `user`, `session`,
`jwks`, …). App tables reference `neon_auth."user".id` as plain indexed text,
deliberately without a cross-schema FK, so Neon's managed migrations never
block ours.

## Run locally (Windows)

```powershell
cd backend
uv sync
uv run python -m app        # http://127.0.0.1:8000/health, docs at /docs
```

Use `python -m app`, **not** the bare `uvicorn` CLI: psycopg async needs a
selector event loop on Windows and uvicorn builds its own loop (see
`app/winloop.py`). If you must use the CLI:
`uv run uvicorn app.main:app --loop app.winloop:loop_factory`.

## Run in Docker

```powershell
docker compose up --build backend      # from the repo root
```

The root `.env` is injected at runtime (`env_file`) and excluded from the
build context — secrets never enter the image. Linux containers don't need
the loop shim.

## Migrations

```powershell
cd backend
uv run alembic upgrade head                       # dev (default)
$env:APP_ENV = "prod"; uv run alembic upgrade head; Remove-Item Env:\APP_ENV
# or inside Docker:
docker compose run --rm backend uv run --no-sync alembic upgrade head
```

Both environments must always be migrated to head. Autogenerate a revision
after model changes: `uv run alembic revision --autogenerate -m "..."` —
review the generated file before applying (constraint names are
deterministic via the naming convention in `app/models/base.py`).

## Schema (v1)

| Table | Purpose |
|---|---|
| `reports` | one uploaded document; unique `(user_id, sha256)` so re-uploads dedupe |
| `pages` | unit of extraction (one page = one model request); `image_sha256` feeds the cache |
| `extractions` | **append-only** engine runs (engine, model, prompt_version, full contract JSON, validity); cache key = `(page, engine, prompt_version)` |
| `extracted_items` | contract items flattened for querying; values stay text-as-printed; `loinc_code` reserved for the normalization phase |
| `quota_ledger` | daily request counter per provider model — load-bearing at Gemini's 20 req/day/model free tier (Pacific reset day) |
