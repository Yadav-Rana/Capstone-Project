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

## Look, theme, motion

- **Tokens, not colours, in components.** `src/app/globals.css` defines the
  semantic set (`bg`, `surface`, `surface-2`, `border`, `fg`, `muted`,
  `accent`, `accent-strong`, `accent-soft`, `accent-fg`, `warn`, `bad`,
  `info` + `-soft`) for `:root` (light: bright cream + sage) and `.dark`
  (green-charcoal, lifted sage). Tailwind 4 exposes them as `bg-surface`,
  `text-muted`, `border-border`, `bg-accent` … so a component never knows
  which theme it is in. Every text/surface pair clears WCAG AA.
- **Dark mode is the user's choice, never the OS's.** `next-themes` with
  `enableSystem=false`, `defaultTheme="light"`, persisted in
  `localStorage["sehat-theme"]`; the toggle lives in the header and on the
  auth screens (`src/components/theme-toggle.tsx`) and also updates the
  browser `theme-color`. `@custom-variant dark` keys Tailwind's `dark:` on
  the `.dark` class, not on `prefers-color-scheme`.
- **Logo.** One SVG (`src/components/logo.tsx` for React, `src/app/icon.svg`
  as the favicon source). `node scripts/render-icons.mjs` renders the PNG
  set (`public/icons/*`, `apple-touch-icon.png`; maskable variant with the
  safe-zone padding) with the Playwright Chromium; `favicon.ico` is built
  from the 64 px PNG with Pillow (see the worklog).
- **Motion.** Lenis smooth scrolling (`ReactLenis root` in `providers.tsx`,
  touch stays native). anime.js v4 for micro-interactions only:
  `useReveal()` (`src/lib/motion.ts`) staggers a list's children in on
  mount; the theme toggle spins its icon. Everything respects
  `prefers-reduced-motion` and the layout never depends on an animation.

## Structure (feature-driven)

```
src/app/            routes only: layout, providers, manifest, auth pages,
                    reports/, api/auth/[...path]
src/lib/auth/       server.ts (createNeonAuth) · client.ts (createAuthClient)
src/lib/api/        client.ts (bearer + fetch) · reports.ts / predictions.ts /
                    vitals.ts / preferences.ts / trends.ts / glossary.ts
                    (TanStack hooks)
                    · types.ts (mirror of backend/app/schemas.py)
src/i18n/           config.ts (locales en/hi/pa, cookie, Accept-Language)
                    · server.ts (getLocale/getDictionary) · client.tsx
                    (I18nProvider, useT, useLocale) · dictionaries/ (en.ts
                    is the typed reference; hi.ts, pa.ts must match it)
src/lib/format.ts   printed-range comparison, confidence levels, dates
src/components/     ui/ (button, card, badge, spinner) · app-shell.tsx
                    · logo.tsx · theme-toggle.tsx
src/lib/motion.ts   useReveal / pressFeedback (anime.js)
scripts/            render-icons.mjs (PNG icon set from icon.svg)
src/features/       home/ · reports/ (upload, list, detail, page-viewer,
                    items-list) · trends/ · doctor/ · glossary/
                    (explanation-panel, test-info, glossary-screen,
                    entry-details) · language/ · consent/ (consent-screen,
                    consent-gate, consent-card) · predictions/ · profile/
                    · voice/ · auth/
```

## Layout and loading conventions

- Every screen renders inside `Page` (`src/components/page.tsx`): `wide`
  (dashboards, the report page) or `reading` (forms, notices, glossary,
  doctor sheet), both centred in the shell, with `PageHeader` / `Section`
  for identical title spacing. `html { scrollbar-gutter: stable }` keeps
  the width the same between a short page and a long one, so nothing
  shifts sideways when switching tabs.
- Loading states are **skeletons** shaped like the content
  (`src/components/ui/skeleton.tsx`: list rows, cards, text lines), never a
  lone spinner - the layout is already in place when the data lands.
- Work outlives its screen: an upload is a keyed mutation shown in the
  **activity bar** under the header until it finishes (with an *Open*
  link), the last voice result lives in `src/lib/voice-store.ts` so
  leaving Speak mid-processing and coming back shows what was heard, and a
  page being read by the AI keeps going on the server (the report page
  polls again when reopened).
- The language switcher is a custom menu (button + listbox, keyboard and
  outside-click aware), top-right next to the theme toggle everywhere.

## Screens

- **Home** — greeting + the four big actions (Upload / Speak / Trends /
  Doctor; the last three are "Coming soon" until their slices land) and
  recent reports.
- **Upload** — PDF/JPG/PNG ≤25 MB, client-side checks, then
  `POST /reports`; an identical file opens the existing report (API 200).
  A one-line disclosure says photos and scans are read by an AI service
  after masking and text-layer PDFs never leave; without consent, a note
  links to the notice.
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
  Without consent the panel offers "Read the notice and decide" instead
  (and a 403 from the API says the same). Once a page was sent, "Show
  what was sent" swaps the image for the masked copy
  (`…/image?sent=true`) with a count of the details painted over.
  **Verify & correct:** every value has Looks right / Fix / Remove (and
  Undo); Fix opens the page image cropped to that value's evidence box next
  to the form; a progress bar counts checked values with "confirm the
  remaining N"; boxes on the page are coloured by verdict. Only checked
  values feed the precaution cards. **What does this mean?** on every mapped value opens
  its grounded explanation (`GET …/explanation`): the vetted glossary
  entry, and - only once the value is checked - the sentence comparing it
  with the range printed on this report plus the matching paragraph, then
  "only your doctor can say what this means for you" and the MedlinePlus
  source. Unchecked values show the description with a "check this value
  first" note; nothing is generated.
- **Trends** — `GET /trends` as one card per test (Recharts): latest value,
  the line across every report with the latest printed range shaded,
  out-of-range points as hollow diamonds (shape + label, not colour alone),
  a table view, a body-system filter, and a prompt when values are still
  unchecked; every card has "About this test" from the glossary. Then the
  precaution cards and logged vitals.
- **Doctor** — a printable summary from checked values (flagged latest
  results, latest vs previous per test, recent readings, precaution bands,
  reports included). "Print or save as PDF" uses the browser; print hides the
  app chrome and always uses the light colours.
- **Glossary** (`/glossary`) — every test in the LOINC catalogue in the
  interface language (`GET /glossary?locale=`): search by name, filter by
  body system, expand an entry for what / why / above / below / what
  affects it, with its MedlinePlus source. Reached from Home and Trends.
- **Language** — first screen after login (while `GET /preferences` has no
  locale): English / हिंदी / ਪੰਜਾਬੀ, each in its own script; tapping one
  switches the screen, Continue saves it to the account. The top bar has a
  switcher everywhere (the sign-in pages too, browser-only there): a custom
  menu next to the theme toggle, every language in its own script, full
  keyboard support (arrows, Enter, Escape). The
  locale lives in a cookie and is resolved on the server (`<html lang>`,
  page titles). A browser with the cookie keeps its choice; one without it
  (a new device) adopts the account's language after login.
- **Consent** (`/consent`) — right after the language screen on first
  login, and again whenever the notice version changes (`consent.version
  != consent.current` on `GET /preferences`); reachable any time from
  Profile. What is sent and to whom (a masked page to Gemini, a voice clip
  to Bhashini), the one purpose, masking with a drawn example and its
  limits, what never leaves, not medical advice, and the choice. "I agree"
  / "Not now" both save (`POST /preferences/consent`), so the screen never
  nags; the API refuses to send anything until "I agree". Speak says
  whether the clip leaves (Bhashini) or stays (local Whisper); Profile
  shows the current answer with "Change your answer".

## Demo data

`demo/reports/` holds nine invented lab reports (three patients with a
story each, one phone photo for the masking path, one dengue panel with
a qualitative row) and `demo/README.md` a ten-minute walkthrough.

## Testing

`tests/` is **local only, gitignored** (same policy as `backend/tests/`).
`tests/run.py` (run with the backend venv, both dev servers up) does:
(1) the HTTP auth chain — sign-up through the Next handler, first-party
Secure cookies, `/api/auth/token` JWT with the dev branch's iss/aud, the
backend accepting it and rejecting a tampered one, proxy redirects,
sign-out revocation; (2) Playwright (`tests/app.spec.ts`) on a Pixel 7 and
a 1280×800 desktop: sign-up → upload the 3-page fixture → text-layer items
with boxes → AI read of the scanned page (stub engine, zero quota) →
duplicate upload → sign-out/in → wrong password, with the OS set to
prefer dark (the app must stay light), the toggle persisting across reload
and full navigations, and **zero console errors/warnings** (a hydration
mismatch fails the run); (3) deletes every e2e
user/report on the dev branch. Browsers live under `D:\apps\playwright`
(`PLAYWRIGHT_BROWSERS_PATH`).

```powershell
cd frontend
..\backend\.venv\Scripts\python.exe tests\run.py      # or "1" / "2" for one part
```
