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
- `GEMINI_API_KEY` — optional; falls back to `~/.gemini/api_key` (same
  lookup as the vlm bench runner, never committed)
- `GEMINI_MODEL` (default `gemini-3.7-flash`), `GEMINI_DAILY_LIMIT`
  (default 20 — the *measured* free tier, requests/day/model)
- `EXTRACT_ENGINE` — `gemini` (default) or `stub` (canned no-network engine
  for dev/E2E testing; exercises the full pipeline with zero quota spend)
- `AUTO_EXTRACT` — `true` runs extraction right after ingestion (default
  off so test uploads don't silently burn the daily quota)
- `PORT` — server port for `python -m app` (default 8000)
- `NEON_AUTH_URL` / `NEON_AUTH_URL_DEV` — optional; Neon Auth runs **one
  auth server per branch**, and the URL is derived from the selected DB
  endpoint (`https://<endpoint>.neonauth.<region>/<db>/auth`) unless set
- `AUTH_MODE` — `jwt` (default: verify Neon Auth bearer tokens) or `header`
  (trust `X-User-Id`, for local curl/Swagger poking only — the app refuses
  to start with it under `APP_ENV=prod`)

Identity is **Neon Auth** (managed `neon_auth` schema — `user`, `session`,
`jwks`, …). App tables reference `neon_auth."user".id` as plain indexed text,
deliberately without a cross-schema FK, so Neon's managed migrations never
block ours.

## Authentication

Every `/reports*` call needs `Authorization: Bearer <jwt>` where the JWT
comes from Neon Auth's `/token` endpoint (frontend: `authClient.token()`,
or the `set-auth-jwt` header of `getSession()`). `app/auth.py` verifies it
against the branch's JWKS (`<auth_url>/.well-known/jwks.json`, EdDSA/
Ed25519, cached an hour, auto-refreshed on an unknown `kid`), checks
`iss`/`aud` (= the auth host origin) and `exp`, and takes the user id from
`sub`. Bad/missing token → `401` + `WWW-Authenticate: Bearer`; banned user →
`403`; JWKS unreachable → `503` (retry, the token may be fine). Tokens live
15 minutes — the client refreshes via `/token`, the API never mints tokens.
Email+password sign-up is enabled on both branches (no email verification
step), so a test user + token is a two-request script (see `tests/`).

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
cd backend
docker compose up --build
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

## API (so far)

- `POST /reports` — upload a PDF/JPEG/PNG (≤25 MB). Dedupe by content hash:
  re-uploading the same bytes returns the existing report with `200` instead
  of `201`. Ingestion runs as a background task: text-layer probe per page,
  digital pages store their text (no model call ever), scanned pages are
  rendered to PNG at 200 DPI under `data/pages/<report_id>/` with an
  `image_sha256` cache key, awaiting the extraction step.
- `GET /reports` / `GET /reports/{id}` — list and detail (with per-page
  status) for polling.
- `POST /reports/{id}/extract` — queue the extraction engine over every
  eligible scanned page (`pending`/`failed`). Per page, in cost order:
  already-valid extraction → mark done; **cache-by-hash** (any page with the
  same `image_sha256`, cross-report) → copy the payload with `cached_from`
  lineage, zero requests; else spend one `quota_ledger` slot atomically and
  call the engine. Quota exhausted leaves pages `pending` for a later run
  (Pacific-midnight reset), never `failed`.
- `GET /reports/{id}/items` — structured items per page from the **newest
  valid extraction** (append-only lineage: re-runs add rows, newest wins).
- Identity is the verified bearer token's `sub` (see Authentication); every
  query is scoped to it, so another user's report id is a `404`.

## Extraction engines (`app/vlm/`)

Engines sit behind one interface (`engines.Engine`): each owns its confirmed
box convention and returns contract-space output; `app/extract.py` judges
every engine with the same vendored contract (`app/vlm/contract.py`, copied
from `vlm/contract/` — source of truth stays there, re-vendor deliberately
on a contract version bump; parity is fixture-tested). `GeminiEngine` ports
the step-6 bench runner (12/12 contract-valid): v2 prompt verbatim,
`gemini-3.7-flash`, norm1000 boxes. Raw model text is kept on disk next to
the page image as evidence (`<index>.<engine>.raw.txt`).

## Testing

E2E API test scripts live in `backend/tests/` — **local only, gitignored by
owner decision** (never committed). The suite spawns real servers per phase
against the dev DB **with real Neon Auth users and JWTs** (signed up on the
dev branch's auth server, deleted afterwards), covers bearer verification
(missing/garbage/tampered/forged-key/alg=none/unknown-kid/spoofed header,
header-mode and the prod guard), upload/ingestion edge cases, every
extraction path (stub engine → zero quota), quota blocking, and
auto-extract, then deletes everything it created. `uv run python tests/e2e_api.py` (add
`--live` for one real Gemini request).

## Schema (v1)

| Table | Purpose |
|---|---|
| `reports` | one uploaded document; unique `(user_id, sha256)` so re-uploads dedupe |
| `pages` | unit of extraction (one page = one model request); `image_sha256` feeds the cache |
| `extractions` | **append-only** engine runs (engine, model, prompt_version, full contract JSON, validity); cache key = `(page, engine, prompt_version)` |
| `extracted_items` | contract items flattened for querying; values stay text-as-printed; `loinc_code` reserved for the normalization phase |
| `quota_ledger` | daily request counter per provider model — load-bearing at Gemini's 20 req/day/model free tier (Pacific reset day) |
