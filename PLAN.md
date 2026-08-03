# Development Kickoff Plan

> Companion to `PROJECT_OVERVIEW.md` (the what/why). This is the how-we-build. Brief on purpose — iterate as we go.

## 1. Design Direction

- **Mobile-first PWA**, but desktop is a first-class citizen — web layout is the *expanded* version of mobile (multi-column dashboard), not a stretched phone screen.
- **Visual reference:** Dribbble health-dashboard concept (saved: soft sage-green + cream/warm-neutral palette, rounded cards, pill-shaped metric rows with icon + value + sparkline, calendar strip for history). Keep the palette and card structure; alter freely as we go.
- **Deviations from the reference (deliberate, for our audience & safety):**
  - No "health score" / "disease risk" style framing — that reference pattern implies diagnosis; we never do that.
  - Fewer items per screen, larger touch targets, icon + audio support everywhere (low-literacy users).
  - Bump text contrast above the reference's beige-on-cream (WCAG AA minimum).
- **Button-first UI, not chat** (decided): 4 big home actions — Upload report / Speak to log / My trends / For the doctor. Guided question chips instead of a free-text box.
- Clean and minimal; animation is seasoning, not the meal.

## 2. Frontend

- **Next.js (TypeScript)** — PWA setup from day one
- **Tailwind CSS**, **Recharts** (trends), **TanStack Query** (server state / caching)
- **Lenis** (smooth scroll), **anime.js** (micro-interactions only — used sparingly)
- **Auth: Clerk** (free tier is 10k MAU — plenty). If it ever doesn't fit → free alternative (Auth.js / Supabase Auth).
- **Admin panel (GOD mode):** owner-only, role-gated route group, fully separated from the user surface — manage users, view extraction jobs/quota usage, moderate glossary content, feature flags.

## 3. Backend

- **Python / FastAPI**, **PostgreSQL (local for now)**
- **Docker from day one** — `docker-compose` (api + postgres + worker); containerization is a must.
- **Dev/prod parity as a rule:** same containers, config via env vars only, no "works on my machine" drift.
- Free prod targets: Vercel (frontend) + Railway/Render (API + Postgres). Decide at deploy time.

## 4. AI Setup

- Per `PROJECT_OVERVIEW.md` §4: Gemini Flash free tier (vision) + Groq (text) + local fallbacks.
- **Open-weight VLM (Qwen2.5-VL via Ollama): runs on owner's PC first.** Once the pipeline is stable, move it off to a free deployment if one exists (HF Spaces / Colab tunnel / etc.) to save local CPU; if not, PC stays the fallback host.
- **Free-first principle:** for every need, find the free tier or a workaround before anything paid. Paid = last resort, and there is no paid budget.

## 5. Project Structure

- Repo layout: two top-level folders — **`frontend/`** and **`backend/`** (first setup step).
- Industry-standard structure inside each: **feature-driven architecture** (or DDD-lite for backend) — final call when we scaffold, but no dumping-ground `utils/` folders, no God files. Structure so scaling never forces a rewrite.

## 6. Order of Work (when we start)

1. Create `frontend/` + `backend/` skeletons (Next.js TS + FastAPI), Docker compose up, hello-world both ends talking
2. Postgres schema v1 (users, reports, extracted_values, vitals_logs, medications)
3. Clerk auth wired, role model (user / admin)
4. Month 1 of the build plan (extraction pipeline) — see `PROJECT_OVERVIEW.md` §7
5. README — pending (tomorrow)

## Open items

- [ ] README.md
- [ ] Final call: feature-driven vs DDD structure (at scaffold time)
- [ ] Verify Clerk free tier at signup; else pick alternative
- [ ] Free VLM hosting research (later, after pipeline works locally)
