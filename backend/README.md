# Sehat Sathi Backend — Getting Started

FastAPI + SQLAlchemy 2.0 (async, psycopg3) + Alembic on **Neon Postgres**,
built against the vlm extraction contract (`vlm/contract/schema.json`) — the
DB stores what the contract guarantees, never an engine-specific shape.

## Configuration

One gitignored **`backend/.env`** is the single source of truth (each
component owns its env file: `frontend/.env.local`, `vlm/.env`, this one):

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
- `STALE_AFTER_S` (default 900) / `RECOVERY_INTERVAL_S` (default 60) —
  recovery sweep thresholds (see below); `STALE_AFTER_S` must exceed the
  engine call timeout (300 s), enforced at startup in prod
- `PORT` — server port for `python -m app` (default 8000)
- `DB_PREFER_IPV4` (default true) — pin every new DB connection to the
  host's A record (`app/db.py`). Networks with a broken IPv6 path make
  libpq stall ~45 s per connect on the AAAA record before falling back;
  TLS still verifies the hostname. Set false where IPv4 is unavailable.
- `CORS_ORIGINS` — comma-separated browser origins allowed to call the API
  directly with a bearer token (default `http://localhost:3000,
  http://127.0.0.1:3000`; add the Vercel URL at deploy time)
- `NEON_AUTH_URL` / `NEON_AUTH_URL_DEV` — optional; Neon Auth runs **one
  auth server per branch**, and the URL is derived from the selected DB
  endpoint (`https://<endpoint>.neonauth.<region>/<db>/auth`) unless set
- `AUTH_MODE` — `jwt` (default: verify Neon Auth bearer tokens) or `header`
  (trust `X-User-Id`, for local curl/Swagger poking only — the app refuses
  to start with it under `APP_ENV=prod`)
- `OWNER_EMAIL`, `RESEND_API_KEY` — where account-deletion requests are
  mailed, through Resend's free tier (`app/account.py`). Without a verified
  domain Resend sends only from `onboarding@resend.dev` and only to the
  address the Resend account was opened with, so open it with
  `OWNER_EMAIL`. No key = requests are stored but not mailed; the recovery
  sweep mails them once a key is set. `MAIL_FROM` overrides the sender.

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

`python -m app` listens on **both** loopback addresses (127.0.0.1 and ::1):
browsers resolve `localhost` to ::1 first and a refused IPv6 connect cost
~2 s per API call on Windows before the IPv4 retry. Before starting it,
make sure nothing else holds port 8000 (`netstat -ano | findstr :8000`) -
a stale server from an earlier session answers with old code and old
response shapes, which looks exactly like a frontend bug.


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

`backend/.env` is injected at runtime (`env_file`) and excluded from the
build context — secrets never enter the image. Note the `~/.gemini/api_key`
fallback does not exist inside the container, so `GEMINI_API_KEY` must be
set in `backend/.env` for the Gemini engine to work under Docker. Linux containers don't need
the loop shim.

Uploads and rendered page images live in the named volume `backend-data`
(mounted at `/app/data`), so `docker compose up --build` and container
recreates keep them; only `docker compose down -v` deletes them. After a code
change, always `up --build` — a plain `up` reuses the old image.

If the files are ever lost while the DB rows survive (a container run without
the volume), the report shows "Couldn't read" and the log says *image missing
on disk*. Re-uploading the same file restores it: the upload endpoint answers
200 with the same report id and re-runs ingestion.

## Database round trips (`app/db.py`)

Neon is about 260 ms away per round trip from the owner's network, so a
GET used to cost a full second before any work: ping, BEGIN, SELECT,
ROLLBACK. Two rules keep reads at one trip: the pool pre-ping only runs
for a connection idle longer than 20 s (`PING_AFTER_S`), and GET
endpoints use `get_read_session` - the same pool in AUTOCOMMIT isolation,
so a SELECT is a single statement with no transaction around it. Writes
keep `get_session` (transactional). Queries that walk report -> page ->
extraction use `joinedload` for the many-to-one hops so they ride in one
SELECT; the predictions endpoint fetches the latest stored assessment per
condition in one `DISTINCT ON` query.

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
  of `201`. Ingestion runs as a background task: every page is rendered to
  PNG at 200 DPI under `data/pages/<report_id>/` (uniform page viewer) with
  an `image_sha256`; the text-layer probe decides the kind per page.
  **Digital pages are parsed into items right there** (`app/digital.py`,
  engine `pdftext`, zero model cost) and come back `extracted`; scanned
  pages wait `pending` for the extraction step.
- `GET /reports` / `GET /reports/{id}` — list and detail (with per-page
  status) for polling.
- `DELETE /reports/{id}` — `204`, a **soft delete**: `reports.is_deleted`
  is set and nothing else changes - every row (pages, extractions, values,
  checks) and every file stays. Every read filters deleted reports out, so
  from then on the report, its values, page images (the sent copy too),
  reviews, explanations and `/extract` are `404`, and trends, precautions
  and the doctor summary (computed at read time) no longer count it. The
  one-report-per-user-and-file rule covers live reports only (partial
  unique index), so the same file can be uploaded again as a new report.
  `409` while a page is being read or the report ingested; work stranded by
  a crash, older than `STALE_AFTER_S`, does not block. A second delete is
  `404`. There is no restore endpoint.
- `POST /reports/{id}/extract` — queue extraction over every eligible page:
  scanned pages (`pending`/`failed`) go to the VLM engine; digital pages
  are re-parsed only if they lack a valid `pdftext` row at the current
  parser version (crash recovery / parser upgrade, still zero cost). Per
  scanned page, in cost order: already-valid extraction → mark done;
  **cache-by-hash** (any page with the same `image_sha256`, cross-report) →
  copy the payload with `cached_from` lineage, zero requests; else spend one
  `quota_ledger` slot atomically and call the engine. Quota exhausted leaves
  pages `pending` for a later run (Pacific-midnight reset), never `failed`.
  A scanned page would leave the server, so without the owner's consent
  (`app/consent.py`) the request is `403 consent required` - and the
  worker checks again before every send. The engine only ever receives
  the **masked copy** of the page (`app/redact.py`, below).
- `GET /reports/{id}/pages/{index}/image` — the rendered PNG of one page
  (any kind), `Cache-Control: private`; ownership checked through the
  report, so a foreign or unrendered page is a `404`. Needs the bearer
  header like everything else (the frontend fetches it into an object URL).
  `?sent=true` returns the masked copy that actually left the server for
  this page (`404` until it has); the page's `redaction` field on
  `GET /reports/{id}` carries the audit (boxes in 0-1000 space + reasons).
- `GET /reports/{id}/items` — structured items per page from the **newest
  valid extraction** (append-only lineage: re-runs add rows, newest wins).
  The `engine` field tells the client where a page's items came from
  (`pdftext` text layer vs a VLM); the shape is identical. Each item carries
  its `id` and `review` — the user's verdict (`unreviewed` / `confirmed` /
  `corrected` / `rejected`) plus the effective fields, and `review.check`:
  the plausibility warning on those fields (`app/plausibility.py`, below),
  `null` when nothing is wrong that the text can tell.
- `POST /reports/{id}/items/{item_id}/review` — verify-and-correct one value
  (`app/review.py`): `{action: confirmed|corrected|rejected|reset, name?,
  value?, unit?, ref_low?, ref_high?, keep_unusual?}`. Append-only
  `item_reviews` rows, newest wins; the extracted value is never edited. A
  correction that changes nothing is stored as `confirmed`. A value from a
  superseded extraction (the page was read again) is `409`. Confirming or
  correcting into a value that cannot be real is `422` with
  `detail: {code: "implausible", message, check}` unless `keep_unusual:
  true` (the page is the record and a lab can misprint); the override is
  stored on the row (`kept_unusual`).
- `POST /reports/{id}/pages/{index}/items` — add a value the reader missed:
  `{name, value, unit?, ref_low?, ref_high?, keep_unusual?}` → `201` item.
  It joins the page's current read as a row with `added_by_user: true` and
  no box, checked on the spot (a `confirmed` review is written with it), so
  trends, predictions, explanations and the doctor summary use it and Fix /
  Remove / Undo work as usual. Same impossible-value rule (`422` unless
  `keep_unusual`); `409` when the page has not been read yet. It is never
  in the extraction payload, so a cache-by-hash copy for another user never
  carries it; a page read again starts a new list, like every value.
- `POST /reports/{id}/pages/{index}/confirm` — confirm every still-unreviewed
  value on a page (existing verdicts are kept); `409` if the page has no
  values yet. Values that cannot be real are left unreviewed and counted:
  `{confirmed, needs_look}`.
- `GET /predictions` · `GET/POST /profile` — the precaution layer
  (`app/predictions/`, PLAN §7): three banded cards, computed from the health
  profile, logged vitals and **only confirmed or corrected** report values.
- `GET/POST /vitals` · `POST /vitals/voice` — vitals logging; the voice
  endpoint takes a clip + `language` (`hi`/`en`/`pa`), transcribes it
  (Bhashini, local Whisper as fallback - and Whisper only, without the
  user's consent to send the clip out) and returns candidates only, each
  with a `check` when it cannot be real. `POST /vitals` refuses such a
  reading outright (`422`, `detail.code "implausible"`): no paper backs a
  logged vital, so it is a slip, never kept.
- `GET /trends` — every confirmed/corrected lab value grouped by LOINC code
  (`app/loinc.py` maps printed names, `app/trends.py` builds the series):
  one series per test across all reports and labs, in one canonical unit,
  in report-date order, with the printed range converted and flagged; plus
  counts of unchecked values, unmapped names and values whose unit did not
  fit the test (left out, never plotted on a wrong scale) or that cannot
  be real but were kept as printed (`skipped_unusual`). Items served by
  `GET /reports/{id}/items` carry the same code, computed from the checked
  name.
- `GET/POST /preferences` — `{locale: en|hi|pa|null, consent: {version,
  given, current, answered_at}}`; locale is null until the user picks a
  language on the first screen after login; the consent screen is due
  whenever `version != current`.
- `POST /preferences/consent` — `{version, given}`: the answer to the
  consent notice (`app/consent.py`). `version` must be the current one
  (`409` otherwise); `given: false` is an answer too (declined, or
  withdrawn later from Profile).
- `GET / POST / DELETE /account/deletion-request` — asking for the whole
  account to be erased (`app/account.py`, table `deletion_requests`,
  migration `5d1c9e7a3b20`). POST `{reason, note?}` (`reason` one of
  privacy / not_useful / hard_to_use / other_app / other; note <= 1000
  chars) stores the request with the account's email from `neon_auth."user"`
  and mails the owner; with one already open it returns that one (`200`, a
  partial unique index keeps it to one). At most 3 a day (`429`). GET
  returns the open request or `null`; DELETE withdraws it (`204`, `404` when
  none) and mails the owner that it was withdrawn - unless the first mail
  never went. Nothing is erased automatically: the owner does it by hand.
  A mail that fails is retried by the recovery sweep (up to 8 attempts).
- `GET /glossary?locale=` — the vetted plain-language glossary
  (`app/glossary/`, PLAN §10): one entry per LOINC code in the catalogue,
  six fields (name, what, why, high, low, affects) written from the
  MedlinePlus pages cited per entry, in en/hi/pa. Static content, validated
  at import; no model generates any of it.
- `GET /reports/{id}/items/{item_id}/explanation?locale=` — the grounded
  explanation of one value (`app/explain.py`): the glossary entry for its
  LOINC code plus, **only once the value is confirmed or corrected**, how
  it compares with the range printed on this report and the matching
  high/low paragraph. Unreviewed or rejected values get the description
  alone; a checked name outside the catalogue is `404`; a superseded
  page read is `409`.
- **Impossible values** (`app/plausibility.py`, `plausibility-v1`): every
  catalogue test has a span no living person's result falls outside -
  deliberately far wider than any reference range, to catch misreads and
  unit slips (140 under g/dL is a g/L number; 65 % HbA1c is a lost decimal
  point), never to judge real extremes. Checked on the value converted from
  its printed unit, so 140 g/L passes. Also flagged: a printed range whose
  low end is above its high end, a blood pressure that cannot be a pair
  (300/20, 80/120). Kept impossible values stay out of trends, predictions
  and the explanation's high/low; a reversed range is not used for flags.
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

**Backup model** (`EXTRACT_FALLBACK_MODEL`, default `gemini-3.5-flash`,
chosen on the same 12-page benchmark - vlm/README.md 5c): a scanned page the
main model could not read - an error after its own retries (an outage, a
timeout), an answer that fails the contract, or its daily quota spent -
goes to the backup, on its own quota_ledger row
(`EXTRACT_FALLBACK_DAILY_LIMIT`, 20). The page is masked once and the same
masked copy goes to both; a masking failure sends nothing anywhere. The read
records the model that produced it (`model_id`), which the report page
shows. Only when every model is at its daily limit does the page wait
(`pending`); when every model it reached failed, it is `failed` and "Try
again" re-runs the ladder. Empty `EXTRACT_FALLBACK_MODEL` = no backup. It also
takes a comma-separated list, tried in order, each model on its own daily
quota row - the default is `gemini-3.5-flash,gemini-3.8-flash,gemini-3.6-flash`
since 2026-12-04, when 3.7 and 3.5 both answered 503 "high demand" for an
hour (3.6 is not benchmarked; the contract still judges its reads). Tests
use `STUB_FAIL` (the main stub fails like an outage) and
`STUB_FALLBACK_MODEL`.

### Recovery sweep (`app/recovery.py`)

Two states are written before slow work and cleared after it, so a crash
in between would strand them forever: a page `extracting` (set with the
quota slot right before the model call) and a report `processing` (set
before ingestion). The sweep releases pages `extracting` for longer than
`STALE_AFTER_S` (default 900 s) back to `pending` — the spent slot stays
spent, the ledger is honest — and re-runs ingestion from the stored upload
for reports `processing` (or still `uploaded`: the task died before its
first commit) that long; their partial pages are dropped, the upload is
content-addressed on disk. It runs at startup, every
`RECOVERY_INTERVAL_S` (60 s), and scoped to one report on
`POST /reports/{id}/extract`, which answers `409 "ingestion had stalled and
was re-queued"` when it re-queues. `STALE_AFTER_S` must exceed the longest
legitimate engine call (Gemini: 300 s); prod refuses to start otherwise.

### Digital pages: `pdftext` (`app/digital.py`)

A page with a real text layer never costs a request. pdfplumber yields the
exact printed lines with character positions, so boxes are real (the parsed
box of a line coincides with the rendered ink, portrait and `/Rotate`d
landscape alike). The parser is precision-first: a line is scanned for row
tails `<value> [flag] [unit] [reference range]`; a tail is a result only
when it carries a whitelisted unit **or** a reference range (so `Age : 45
Years`, `Page 1 of 2`, ids, dates and phone numbers are never items), and
multi-column lines yield one row per tail. Values stay strings exactly as
printed, flags (`H`/`L`) go to `raw_text`, header `lab_name`/`report_date`
are taken as printed. Known v1 limits (qualitative results such as
`Non-Reactive`, names wrapped onto their own line) are recorded as page
warnings rather than guessed. The output goes through the same
`contract.validate()` and lineage tables as every engine; `PARSER_VERSION`
is the `prompt_version` slot — bump it after a rule change and
`POST /extract` re-parses digital pages, appending rows and keeping the old
ones as lineage.

## Anonymisation and consent (`app/redact.py`, `app/consent.py`)

Two things leave the server, and only these two: the image of a scanned
page (to Gemini) and a voice clip (to Bhashini). Both need the account's
consent (PLAN §11), checked server-side at the worker and the endpoint.
Before a page image is sent it is **masked**: a local OCR pass (RapidOCR -
CPU, no network, models inside the wheel) finds every printed line, rules
flag the identifiers (patient/name labels, honorifics, age/sex, hospital
ids, referrer, phone/e-mail/Aadhaar, address, ward/bed) and the value box
next to each label, and those boxes are painted black. The lab name and
the report date are kept. The masked PNG is cached by the original's
`image_sha256` under `data/sent/`, the audit lands in `pages.redaction`,
and a redaction failure fails the page rather than sending the original.
`tests/redact_cases.py` measures it: 12 real benchmark reports with no
result row or test name masked, and a synthetic page whose identifiers
are unreadable afterwards while every test row survives.

## Testing

E2E API test scripts live in `backend/tests/` — **local only, gitignored by
owner decision** (never committed). The suite spawns real servers per phase
against the dev DB **with real Neon Auth users and JWTs** (signed up on the
dev branch's auth server, deleted afterwards), covers bearer verification
(missing/garbage/tampered/forged-key/alg=none/unknown-kid/spoofed header,
header-mode and the prod guard), upload/ingestion edge cases, every
extraction path (stub engine → zero quota), quota blocking, and
auto-extract, plus the frontend surface (CORS preflight from the Next.js
origin, page images), then deletes everything it created. `uv run python tests/e2e_api.py` (add
`--live` for one real Gemini request). Sibling suites in the same folder:
`review_api.py` (verify-and-correct, preferences), `trends_api.py`,
`glossary_api.py` (glossary content in three languages, the
verify-before-explain gate, Indian number grouping), `consent_api.py`
(the consent answer, the worker and endpoint gates, the masked copy and
its audit), `redact_cases.py` (masking rules, synthetic and benchmark
pages), `loinc_cases.py`, `prediction_cases.py`, `prediction_api.py`,
`bhashini_smoke.py`.

## Schema (v1)

| Table | Purpose |
|---|---|
| `reports` | one uploaded document; unique `(user_id, sha256)` so re-uploads dedupe |
| `pages` | unit of extraction (one page = one model request); `image_sha256` feeds the cache |
| `extractions` | **append-only** engine runs (engine, model, prompt_version, full contract JSON, validity); cache key = `(page, engine, prompt_version)` |
| `extracted_items` | contract items flattened for querying; values stay text-as-printed; `loinc_code` reserved for the normalization phase |
| `quota_ledger` | daily request counter per provider model — load-bearing at Gemini's 20 req/day/model free tier (Pacific reset day) |
