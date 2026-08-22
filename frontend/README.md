# Sehat Sathi Frontend — Getting Started

Next.js 16 (App Router, TypeScript) PWA, Tailwind 4, TanStack Query,
Neon Auth. Mobile-first; the desktop layout is the expanded multi-column
version of the same screens (PLAN.md §1).

## Configuration

Copy `.env.example` to `.env.local` (gitignored):

- `NEON_AUTH_BASE_URL` — the Neon Auth server of the **same branch** the
  backend's `APP_ENV` selects (one auth server per branch; the backend
  derives it as `https://<endpoint>.neonauth.<region>/<db>/auth`). A token
  minted on the dev branch is rejected by a backend pointed at prod.
- `NEON_AUTH_COOKIE_SECRET` — ≥32 random characters; signs the first-party
  session cookie. Never commit it.
- `NEXT_PUBLIC_API_URL` — the FastAPI backend the browser calls directly
  (default `http://localhost:8000`); that origin must be in the backend's
  `CORS_ORIGINS`.

Dev URL is **http://localhost:3000** — Neon Auth's development allowance is
for the `localhost` origin; `127.0.0.1` is answered with "Invalid origin".
A deployed origin (Vercel URL) has to be added as a trusted origin in the
Neon Auth console.

## Run

```powershell
cd frontend
npm install
npm run dev          # http://localhost:3000
npm run build        # type-checks; npm run lint for eslint
```

Needs the backend up (`cd backend; uv run python -m app`).

## How auth works

`@neondatabase/auth/next` keeps the session in **first-party, HttpOnly,
Secure cookies** on our origin: `src/app/api/auth/[...path]/route.ts`
proxies every auth call to the branch's Neon Auth server, `src/proxy.ts`
(Next 16 middleware) redirects signed-out visitors of `/` and `/reports/*`
to `/auth/sign-in`, and sign-in/up are server actions (`auth.signIn.email`
/ `auth.signUp.email`).

API calls carry a **15-minute EdDSA JWT** as `Authorization: Bearer` —
exactly what `backend/app/auth.py` verifies. The client (`src/lib/api/
client.ts`) fetches it from our own `/api/auth/token` with the cookie,
caches it until a minute before `exp`, and refreshes once on a 401.
Deliberately *not* `authClient.token()`: the SDK adapter routes `/token`
through the same cache as `/get-session`, so after `useSession()` has
populated it the call returns the session object instead of a token —
a silent "signed out" on every fresh page load (found by the browser E2E).

## Structure (feature-driven)

```
src/app/            routes only: layout, providers, manifest, auth pages,
                    reports/, api/auth/[...path]
src/lib/auth/       server.ts (createNeonAuth) · client.ts (createAuthClient)
src/lib/api/        client.ts (bearer + fetch) · reports.ts (TanStack hooks)
                    · types.ts (mirror of backend/app/schemas.py)
src/lib/strings.ts  every user-facing string (Hindi pass = second table)
src/lib/format.ts   printed-range comparison, confidence levels, dates
src/components/     ui/ (button, card, badge, spinner) · app-shell.tsx
src/features/       home/ · reports/ (upload, list, detail, page-viewer,
                    items-list) · auth/
```

## Screens

- **Home** — greeting + the four big actions (Upload / Speak / Trends /
  Doctor; the last three are "Coming soon" until their slices land) and
  recent reports.
- **Upload** — PDF/JPG/PNG ≤25 MB, client-side checks, then
  `POST /reports`; an identical file opens the existing report (API 200).
- **Report** — polls `GET /reports/{id}` every 2 s while ingestion or an
  extraction runs (plus a 2-minute grace window right after queueing,
  because `POST /extract` answers 202 before its background task flips
  pages to `extracting`). Page tabs; the rendered page PNG
  (`GET /reports/{id}/pages/{i}/image`, fetched with the bearer into an
  object URL) with every item's **evidence box** drawn from the 0–1000
  contract coordinates; the items list beside/below it, hover-linked to
  the boxes. Rows show value-as-printed, the printed range, "Above/Below
  printed range" from plain arithmetic on what the lab printed (never a
  judgement), confidence hints, and where the page came from (`pdftext`
  text layer vs an AI engine, cached or not). Scanned pages offer "Read
  with AI" (`POST /extract`); a 409 "re-queued" is shown as a restart.

## Testing

`tests/` is **local only, gitignored** (same policy as `backend/tests/`).
`tests/run.py` (run with the backend venv, both dev servers up) does:
(1) the HTTP auth chain — sign-up through the Next handler, first-party
Secure cookies, `/api/auth/token` JWT with the dev branch's iss/aud, the
backend accepting it and rejecting a tampered one, proxy redirects,
sign-out revocation; (2) Playwright (`tests/app.spec.ts`) on a Pixel 7 and
a 1280×800 desktop: sign-up → upload the 3-page fixture → text-layer items
with boxes → AI read of the scanned page (stub engine, zero quota) →
duplicate upload → sign-out/in → wrong password; (3) deletes every e2e
user/report on the dev branch. Browsers live under `D:\apps\playwright`
(`PLAYWRIGHT_BROWSERS_PATH`).

```powershell
cd frontend
..\backend\.venv\Scripts\python.exe tests\run.py      # or "1" / "2" for one part
```
