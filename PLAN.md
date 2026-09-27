# Development Kickoff Plan

> Companion to `PROJECT_OVERVIEW.md` (the what/why). This is the how-we-build. Brief on purpose — iterate as we go.
> Process record: every work session appends a dated entry to `logs/worklog.md` (append-only — decisions, numbers, commit hashes; fuel for fine-tuning and the thesis).

## 1. Design Direction

- **Mobile-first PWA**, but desktop is a first-class citizen — web layout is the *expanded* version of mobile (multi-column dashboard), not a stretched phone screen.
- **Visual reference:** [Dribbble health-dashboard concept](https://cdn.dribbble.com/userupload/45620195/file/372504ac7a9c68e2ffe580a5c292b8eb.png?resize=2048x1536&vertical=center) — soft sage-green + cream/warm-neutral palette, rounded cards, pill-shaped metric rows with icon + value + sparkline, calendar strip for history. Keep the palette and card structure; alter freely as we go.
- **Deviations from the reference (deliberate, for our audience & safety):**
  - No "health score" / "disease risk" style framing — that reference pattern implies diagnosis; we never do that. *(2026-09-07: narrowed, not dropped — a separated, banded precaution layer is now planned, see §7. Still no health-score gamification, still no diagnosis.)*
  - Fewer items per screen, larger touch targets, icon + audio support everywhere (low-literacy users).
  - Bump text contrast above the reference's beige-on-cream (WCAG AA minimum).
- **Button-first UI, not chat** (decided): 4 big home actions — Upload report / Speak to log / My trends / For the doctor. Guided question chips instead of a free-text box.
- Clean and minimal; animation is seasoning, not the meal.

## 2. Frontend

- **Next.js (TypeScript)** — PWA setup from day one
- **Tailwind CSS**, **Recharts** (trends), **TanStack Query** (server state / caching)
- **Lenis** (smooth scroll), **anime.js** (micro-interactions only — used sparingly)
- **Auth: Neon Auth** (superseded Clerk on 2026-08-21 when the backend went to JWT verification: identity lives next to the data, one auth server per Neon branch, free). Frontend: `@neondatabase/auth/next` — first-party cookie session, 15-min EdDSA JWT as the API bearer.
- **Admin panel (GOD mode):** owner-only, role-gated route group, fully separated from the user surface — manage users, view extraction jobs/quota usage, moderate glossary content, feature flags.

## 3. Backend & Database

- **Python / FastAPI**; **Docker from day one** — `docker-compose` (api + postgres + worker); containerization is a must.
- **Database: PostgreSQL — local (Docker) for dev, [Neon](https://neon.tech) free tier for prod/demo** (decided). Why Neon: scale-to-zero resumes in ~1s (Supabase free pauses after 1 week idle), pgvector support, free DB branching (dev branch vs prod).
- **Migrations: Alembic** — the DB is never "deployed from the repo"; migrations run against it:
  - Migration files live in `backend/` (they version together with the code that needs them — atomic commits).
  - `alembic upgrade head` runs on every deploy/startup → Alembic's `alembic_version` table guarantees the DB is always at the migration matching the deployed code.
  - `DATABASE_URL` and all secrets via env vars only (`.env` local, dashboard env on prod — never committed).
- **Pinned everything:** dependencies pinned in `pyproject.toml` + lockfile (uv/pip-tools); bump the project version in `pyproject.toml` alongside schema/dependency changes so any DB state maps to an exact code version.
- **Dev/prod parity as a rule:** same containers, config via env vars only, no "works on my machine" drift.
- Free prod targets: Vercel (frontend) + Railway/Render (API) + Neon (DB). Report files (PDFs) go to free object storage (Cloudflare R2 10 GB / Supabase Storage), not into Postgres.

## 4. AI Setup

- Per `PROJECT_OVERVIEW.md` §4: Gemini Flash free tier (vision) + Groq (text) + local fallbacks.
- **Open-weight VLM (Qwen2.5-VL via Ollama): runs on owner's PC first.** Deployment ladder once the pipeline is stable:
  1. **HF Spaces ZeroGPU (primary target)** — free accounts (30+ days, verified email) can host **2 ZeroGPU Spaces free** on shared H200 slices; GPU allocated only during inference. Wrap Qwen2.5-VL in a Gradio app → call it as an API from the backend. Caveats: daily GPU-seconds quota + cold starts → it's the fallback path, not the hot path (Gemini stays primary).
  2. **Open-weight-via-free-API (zero hosting)** — same weights, someone else's GPU: OpenRouter `:free` Qwen2.5-VL variants (~50 req/day), Groq free tier Llama 4 Scout (vision), Gemma 3 27B (open weights) via Google AI Studio API. Counts as the open-weight fallback without running anything.
  3. **Colab/Kaggle free GPU sessions** — overnight batch jobs only (sessions die; not an always-on endpoint).
  4. Modal ($30/month recurring free credits, serverless GPU) — best real serverless option but requires a credit card; keep as last resort.
  - **Google AI Studio clarification:** it is a playground for Google's models (Gemini/Gemma) — you cannot build or host a custom/open-weight model there. Its use for us = free Gemma 3 API quota (a separate quota pool from Gemini), nothing more.
- **Free-first principle:** for every need, find the free tier or a workaround before anything paid. Paid = last resort, and there is no paid budget.

## 5. Project Structure

- **One monorepo** (decided — can split later if ever needed; splitting is easy, merging back is not), four top-level folders:
  - **`frontend/`** — Next.js PWA → deploys to Vercel
  - **`backend/`** — FastAPI + Alembic migrations → deploys to Railway/Render
  - **`database/`** — schema docs, seed/anonymized sample data, backup scripts (NOT migrations — those live with backend). No deployment; Neon instance is created once.
  - **`vlm/`** — open-weight VLM serving setup (Ollama/Qwen2.5-VL) → owner's PC first, free hosting later. The one piece that could justify its own repo someday.
- 3 real deployments (frontend, backend, VLM) — all platforms support monorepo subdirectory deploys via root-directory setting.
- Industry-standard structure inside each: **feature-driven architecture** (or DDD-lite for backend) — final call when we scaffold, but no dumping-ground `utils/` folders, no God files. Structure so scaling never forces a rewrite.

## 6. Order of Work (decided: VLM → DB → backend → frontend — build in risk order)

1. **`vlm/` first** — Ollama running on owner's PC; test extraction on real sample reports with the structured-output prompt (§4a schema). *Output of this step: proven extraction JSON shape — the DB schema derives from it.*
   - **Hardware check done (2026-08-04):** i5-12500H, 8 GB RAM, Intel Iris Xe (integrated — no CUDA). **7B is out of reach locally** (Q4 needs ~6 GB + OS overhead → OOM/swap risk, CPU-only = minutes per image). Local plan: **Qwen2.5-VL 3B @ Q4 (~3 GB)** to prove the pipeline plumbing; quality/eval runs of the 7B happen on **Colab/Kaggle free GPU** (Kaggle: 30 h/week); the **ZeroGPU Space becomes the real 7B host** (account is pre-existing, so likely already eligible), earlier in priority than originally planned.
2. **Storage** — pick object storage for report files (Cloudflare R2 vs Supabase Storage) and set it up
3. **`database/`** — schema v1 designed from the real extraction output (users, reports, extracted_values, vitals_logs, medications); create Neon project; draft schema docs/seed data in `database/`, formalized as Alembic migration 001 the moment backend scaffolds
4. **`backend/`** — FastAPI + Alembic init (migration 001 = schema v1), Docker compose up, Clerk auth + role model (user/admin)
5. **`frontend/`** — Next.js TS PWA scaffold, talking to backend — ✅ first slice live 2026-08-22 (auth, upload, report viewer with evidence boxes; browser E2E on mobile + desktop)
6. README — pending
- HF account: ✅ ZeroGPU eligibility confirmed (2026-08-04) — VLM host is available from day one

## 7. Prediction & Precaution Layer (added 2026-09-07)

Tracking/recording now feeds a prediction layer: graded, non-diagnostic **precautions** for a deliberately small set of conditions — blood sugar (type 2 diabetes risk), blood pressure, common heart-disease risk. Not all diseases; only where a validated public model + our data exist.

- **Two tiers behind one `PredictionEngine` interface** (mirrors the extraction-engine pattern: contract-first, versioned output):
  - **Tier 1 — deterministic (core scope):** published risk scores as pure, unit-tested functions — FINDRISC (diabetes; Lindström & Tuomilehto 2003), WHO CVD risk charts 2019 (heart; South-Asia tables), BP banding of logged vitals — plus a least-squares trend projection that flags a value drifting toward the edge of its printed range (needs ≥3 points). Verified against each score's published worked examples.
  - **Tier 2 — learned (extended scope):** scikit-learn logistic regression trained on public datasets (Pima diabetes, UCI heart); interpretable coefficients surfaced as "what drives this"; AUROC + calibration reported honestly.
- **Inputs:** user-confirmed lab values only (LOINC-normalised record) + a short optional profile (age, sex, height/weight, smoking) + vitals from the voice/manual logging slice. Never predicts from unverified extractions.
- **Storage:** append-only `risk_assessments` table (user, condition, model id+version, inputs snapshot, score, band, created_at) — every precaution ever shown is auditable.
- **API/UI:** `GET /predictions`; recompute when new confirmed values land. UI = one precaution card per condition on Trends: three bands only (*no action suggested / worth watching / discuss with your doctor*) + the values that drove it + glossary precaution text + disclaimer. Never a probability, never "you have X".
- **Order:** after verify-and-correct + LOINC/trends land — it consumes confirmed longitudinal data. Migraine / thyroid / anaemia etc. = future scope (needs the symptom diary), not committed.
- Synopsis docx updated 2026-09-07 (new §5.5; objectives, stack, week plan, outcomes, limitations, conclusions; refs added: Lindström & Tuomilehto 2003, WHO CVD Risk Chart Working Group 2019, Pedregosa et al. 2011).
- **Tier 1 BUILT 2026-09-09** (owner pulled it forward for the showcase): `backend/app/predictions/` (FINDRISC, WHO CVD 2019 port, BP banding, trend projection, `DeterministicEngine`), tables `health_profiles` / `vitals_logs` / `risk_assessments` (migration `126c56a9e6da`), `GET /predictions` + `GET/POST /profile`; frontend precaution cards on /trends + report page, /profile form. WHO CVD coefficients + south_asia incidence ported from the MIT-licensed **WHORiskCalculator 1.0.0** CRAN package (Pedot 2026, implements Kaptoge et al. 2019) — port verified digit-for-digit against the R source and cross-computed (scratchpad `verify_who_port.py`, all green).
- ~~**Ordering deviation (temporary, disclosed):** the layer consumed values *as extracted* until verify-and-correct landed.~~ **Resolved 2026-09-14:** `predictions/values.py` now reads only confirmed or corrected report values (unreviewed and rejected ones are ignored), matching "never predicts from unverified extractions".

## 7a. Verify & correct (built 2026-09-14)

Contribution #2 (PROJECT_OVERVIEW §3). Append-only `item_reviews` (migration `87f0866db7f3`): every decision on an extracted value is a new row — `confirmed` / `corrected` (full corrected field snapshot) / `rejected` / `reset` — and the newest row per item wins; `extracted_items` is never edited. API: `GET /reports/{id}/items` carries each item's `id` + `review` (status and effective fields); `POST /reports/{id}/items/{item_id}/review`; `POST /reports/{id}/pages/{n}/confirm` (confirms only still-unreviewed values). Reviews on a superseded extraction are refused (409) so a re-read page must be checked again. UI: per value "Looks right / Fix / Remove / Undo", the page image cropped to the value's evidence box beside the fix form (the §4a "verify against the pixels" screen), a progress bar with "confirm the remaining N", and evidence boxes coloured by verdict. Adding a value the reader missed: built 2026-09-27 (§7c).

## 7c. Impossible values and report deletion (built 2026-09-26)

- **Impossible values (`backend/app/plausibility.py`, `plausibility-v1`):** a span per catalogue test (all 54) that no living person's result falls outside, set far wider than any reference range and wider than intensive-care extremes — its job is catching misreads and unit slips (haemoglobin 140 printed under g/dL, HbA1c 65 %, creatinine 88 under mg/dL), never judging a real but extreme result. The check runs on the value converted from its printed unit, so 140 g/L passes and 140 g/dL does not; a unit the test is not known to come in is not judged. Also flagged: a printed range that reads low above high, and a blood pressure that cannot be a pair (300/20, 80/120). Every item carries `review.check`; confirming or correcting into a flagged value is refused (`422 implausible`) unless the user keeps it as printed (`keep_unusual`, recorded on the review row, migration `4d1c7a2e9b10`) — the page is the record and labs do misprint. "Confirm the remaining N" never confirms a flagged value (`needs_look`). Kept impossible values stay out of trends (counted), predictions and the explanation's high/low; a reversed range is ignored for flags. Logged vitals have no paper behind them, so `POST /vitals` refuses impossible ones and voice candidates arrive flagged. Found on the way: "BP 300/20 and sugar 110" used to log sugar 300 — a lone number next to "BP" was handed to the next keyword along; a BP pair said after "BP" is now always a BP candidate (flagged when it cannot be real).
- **Adding a missed value (`POST /reports/{id}/pages/{index}/items`, built 2026-09-27):** the user types a value the reader skipped; it joins the page's current read as an `extracted_items` row marked `added_by_user` with no evidence box (migration `2f6a8c4d1e57`: `box` nullable), together with a `confirmed` review — the user typed it from the page, so it is checked. Every consumer that reads a page's values (trends, predictions, explanations, the doctor summary, Fix / Remove / Undo) handles it with no special case. Same impossible-value rule. It stays out of the extraction payload, so cache-by-hash copies for other users never carry it. UI: "Add a value the list missed" under every page's values (also when nothing was found), an "Added by you" badge, and in place of the evidence crop a note that it has no box on the page.
- **Report deletion (`DELETE /reports/{id}`) — soft delete (owner decision, 2026-09-26):** sets `reports.is_deleted` (migration `7b3e5f1c2a84`) and changes nothing else; every row and file stays. Every read filters deleted reports out (the owner filter on every report query, trends, prediction inputs, the recovery sweep, the extraction worker), so the report, its values, images and explanations are `404` and trends, precautions and the doctor summary drop it on the next read. The old `unique(user_id, sha256)` became a partial unique index over live reports, so the same file uploads again as a new report. Refused while a page is being read or the report ingested; stranded work does not block. No restore in the app. UI: "Delete report" at the foot of the report page, a confirmation (the report leaves your reports, trends, precautions and summary; it cannot be brought back from the app), then back to the list with a one-time "Report deleted.".

## 7b. LOINC normalisation, trend charts, doctor summary (built 2026-09-18)

- **Normalisation** (`backend/app/loinc.py`, `loinc-map-v1`): 54 common tests (sugar, lipids, CBC, kidney, liver, thyroid, electrolytes, vitamins/iron), each LOINC code **checked against the NLM Clinical Tables LOINC service** (code + long common name), not typed from memory. Token matching on the normalised printed name, specific-first (HbA1c before haemoglobin, HDL/LDL before total cholesterol), with exclusions for ratios, urine tests, absolute counts, CA-125, UIBC etc. Differential counts map only when printed in %. The code follows the **checked** name, so a correction regroups a value; unmapped names are listed, never guessed.
- **Units:** per-test accepted units with molar-mass conversions (glucose, cholesterol family, triglycerides, creatinine, urea/BUN, urate, bilirubin, calcium) and count-scale folding (/cumm, 10³/µL, lakhs/cumm, million/µL). A value in a unit not known for its test is left out of the chart and counted, never plotted on a wrong scale.
- **`GET /trends`:** one series per LOINC code across every report, only confirmed/corrected values, in report-date order, printed range converted alongside and flagged; plus unchecked count, unmapped names and skipped-unit count.
- **Frontend /trends:** Recharts line per test, printed range of the latest report shaded, out-of-range points as hollow amber diamonds (shape + label, not colour alone — the sage/amber pair fails red-green CVD separation), crosshair tooltip, table view, body-system filter.
- **Doctor summary (/doctor):** printable page from checked values — flagged latest results, latest vs previous per test with printed range, recent logged readings, precaution bands, reports included. "Print or save as PDF" uses the browser, so Devanagari/Gurmukhi shape correctly; print always uses the light tokens (dark-theme ink would vanish on paper).

## 9. Localization — English, हिंदी, ਪੰਜਾਬੀ (built 2026-09-14)

- Typed dictionaries in `frontend/src/i18n/dictionaries/` (`en.ts` is the reference shape; `hi.ts`/`pa.ts` must match it exactly, so a missing translation is a type error). Adding a language = one entry in `i18n/config.ts` + one dictionary file.
- Locale comes from a cookie (`sehat-locale`), else `Accept-Language`, else English; resolved on the server in the root layout (`<html lang>`, page titles) and handed to a client provider (`useT()` / `useLocale()`). No `/[lang]/` URL segment: every route, the auth proxy matcher and the Neon Auth redirects stay unchanged.
- The account's choice is stored server-side (`user_preferences`, `GET/POST /preferences`). **First login shows a language screen** (each option written in its own script, with "Choose your language" in that language); a header switcher changes it any time (saves are sent strictly in order). Precedence: a browser that has chosen (cookie) always keeps its choice; a browser that never chose (no cookie — e.g. a new device) adopts the account's language after login. This rule is what stops a late API answer from flipping the screen back (found by E2E: quick pa→hi→en switches ended in Punjabi before it).
- Voice follows: Speak to log defaults to the UI language and offers all three; Bhashini serves Punjabi through the AI4Bharat Indo-Aryan conformer, and the vitals parser reads Gurmukhi keywords and digits.
- Hindi and Punjabi copy is simple everyday language written in-house — reviewed and signed off by the owner (native speaker) on 2026-09-23. API error details stay English and are shown only to English readers; other locales get a translated message by status.

## 8. Voice slice — local Whisper (revised 2026-09-09)

Bhashini ULCA key approval stalled for weeks → the 2026-08-20 escape hatch fired: **local faster-whisper (CPU, `small` int8) is the demo ASR**, behind the same `ASREngine` Protocol so Bhashini slots back in when the key arrives. Built: `backend/app/asr/` (engine + regex-first vitals parser: en / romanized hi / Devanagari, Devanagari digits, "140 over 85" BP phrasing), `POST /vitals/voice` (transcribe → candidates, saves NOTHING), `POST /vitals` confirm + `GET /vitals`; frontend /speak recorder (MediaRecorder → webm/opus). Model cached in `DATA_DIR/models/whisper`; a pre-downloaded dir wins over the Hub (this network resets Python TLS to huggingface.co — the `db_prefer_ipv4` story again; curl works, so fetch out-of-band). `ASR_ENGINE=stub` echoes text uploads for tests. First transcription ~1 min (model load), warm calls seconds.

- **Bhashini live 2026-09-14** (Udyat/ULCA keys approved): `BhashiniEngine` is now the default (`ASR_ENGINE=bhashini`), local Whisper is the automatic fallback (`ASR_FALLBACK=true`) only when Bhashini is unreachable or rejects the keys — never for undecodable audio. Config call (ULCA key, MeitY pipeline `64392f96daac500b55c543cd`) resolves the serviceId per language, cached 24 h with built-in defaults (`hi` → `ai4bharat/conformer-hi-gpu--t4`, `en` → `ai4bharat/whisper-medium-en--gpu--t4`); compute call (inference key) runs with `vad` + `itn`, so spoken Hindi numbers arrive as digits. Browser webm/opus is converted to 16 kHz mono WAV with PyAV (`app/asr/audio.py`). /speak gains a Hindi/English picker (Hindi default, remembered per browser) sent as the `language` form field. Parser extended for the Hindi model's transliterated English ("ब्लड प्रेशर", "बी पी", "ओवर", "बाय") and its spelling noise (nukta, doubled matras).

## 10. Plain-language explanations — vetted glossary, grounded assembly (built 2026-09-23)

The last unstarted core item (PROJECT_OVERVIEW §4 "explanation engine", §5 flow principles 1–2, Month-2 milestone). Decision: **no LLM in the explanation path at all.** The overview already forbids free generation and reserves the LLM for "assembly"; a deterministic template does that assembly with zero hallucination risk and zero quota, and the thesis contribution is the grounding and the verify gate, not the prose. If an LLM paraphrase layer is ever wanted, it goes behind the same API on top of the same vetted text.

- **Glossary (`backend/app/glossary/`, `glossary-v1`):** one entry per LOINC code in the catalogue (54), six fields — name, what, why, high (what a result *above the printed range* can go with), low, affects (everyday things that move the result) — in English, Hindi and Punjabi. English written in-house from the **MedlinePlus (NLM) lab-test pages** cited per code in `sources.json` (every URL fetched, 200); two Indian-context additions (dengue under platelets, Gilbert's syndrome under bilirubin) cite their own MedlinePlus pages. Rules in the folder README: never a diagnosis ("can be seen with", never "you have"), no numbers or thresholds (the app compares only with the range printed on *that* report), no advice. Validated at import — every code in every language, no empty field, a MedlinePlus source per code — so a broken glossary stops the API rather than blanking a screen. Hindi/Punjabi translated in-house; owner (native speaker) review pending as with the UI copy.
- **Grounded assembly (`app/explain.py`):** an explanation is exactly the glossary entry + the value's own checked fields + plain arithmetic against the printed range. `GET /reports/{id}/items/{item_id}/explanation?locale=` returns the description for any mapped value, but the comparison and the high/low paragraph **only once the value is confirmed or corrected** (rejected/unreviewed → description only). The code follows the checked name, so a correction re-explains as the right test or, if unmapped, 404 — never a guess. `GET /glossary?locale=` serves the whole glossary for browsing.
- **UI:** every mapped value on the report page has "What does this mean?" (description + a "check this value first" gate, then the printed-range sentence with the matching paragraph and "only your doctor can say what this means for you"); trend cards have "About this test"; `/glossary` is a searchable, body-system-filtered browse page (also reached from Home and Trends). Sources are linked on every panel.
- **Also fixed on the way:** `parse_number` read Indian-grouped values ("1,50,000") as 1.5 — thousands grouping is now recognised (both "1,50,000" and "12,000"), decimal commas ("5,6") still work; this fed trends and predictions too.

## 11. Anonymisation before external AI calls + consent screen (built 2026-09-25)

PROJECT_OVERVIEW §6 risk 5 (DPDP Act: health data is sensitive, the Gemini free tier may train on inputs) and the Month-2 line "disclaimers, consent screen, anonymization step". Grounded in what actually leaves the server today, and only that: the image of a **scanned** page (to Gemini) and a **voice clip** (to Bhashini). Digital PDFs are parsed locally; explanations, trends and predictions never call anything.

- **Anonymisation (`backend/app/redact.py`, `redact-v1`):** the engine only ever receives a *masked copy* of the page. A local OCR pass (RapidOCR, CPU, models ship in the wheel, ~6 s/page) lists every printed line with its box; rules flag identifier lines — a label (Patient, Name:, Age/Sex, UHID/Reg No/Lab No/Bill, Ref. by, Mobile/Ph./Email, Address, Ward/Bed), an honorific followed by a name (Mr./Mrs./Dr.), or a value shape (10-digit phone, e-mail, Aadhaar) — and a flagged bare label takes the nearest box to its right (its value) plus continuations, stopping at the next column so "Address: … | Report Date: …" keeps its date. The lab name and the report date are kept on purpose (the contract and trends need them). Weak rules (place words, ward/bed) never beat a line that looks like a result (number + unit), so a test row cannot vanish because its name contains "road" or "bed". Fail closed: an OCR error leaves the page failed, never sends the original. The masked PNG is content-addressed by the original's `image_sha256` (`data/sent/`), so re-uploads and other users' copies never re-OCR; the audit (boxes in 0–1000 space with reasons, line count, seconds) is stored on the page row and served on `GET /reports/{id}`; `GET …/pages/{i}/image?sent=true` returns exactly what left. Measured: 12 real benchmark reports, 0 result rows or test names masked; a synthetic page with every identifier kind → none readable after masking, all 9 test rows intact. Known limits, stated on the consent screen: a name printed with no label and no honorific, handwriting the OCR misses, barcodes/QR codes.
- **Consent (`app/consent.py`, `consent-v1`):** stored on the account (`user_preferences.consent_version / consent_given / consented_at`), versioned — the screen returns whenever the notice changes; "Not now" is recorded too so it never nags. **Enforced server-side, not just in the UI:** `extract_report()` (the worker, which auto-extract also reaches) leaves scanned pages pending without it; `POST /extract` answers `403 consent required` when a scanned page would be sent (digital re-parses still `202`); `POST /vitals/voice` picks the local Whisper model instead of Bhashini. `POST /preferences/consent {version, given}` refuses an outdated version (`409`), so a stale tab can never agree to a notice it has not seen.
- **Screen (`/consent`):** after the language screen on first login, and from Profile any time. Plain language in en/hi/pa: what is sent and to whom, the single purpose, masking with a drawn example and its limits, what never leaves, not medical advice, the choice (say no and keep using text-layer PDFs and typed readings; change any time; withdrawing stops further sending but cannot recall what was sent). Upload shows a one-line disclosure and, without consent, a note; the report panel replaces "Read with AI" with "Read the notice and decide"; every sent page has "Show what was sent" with a count of masked details; Speak says whether the clip leaves or stays; Profile shows the current answer.
- **Not in this slice:** a grievance/contact line for the notice (DPDP wants one; needs an owner-provided address), report deletion (built since as a soft delete: §7c - the notice should say deleted reports are hidden, not erased), and Hindi/Punjabi native-speaker review of the new copy (same standing item as §9/§10).

## Open items

- [ ] README.md
- [ ] Final call: feature-driven vs DDD structure (at scaffold time)
- [x] ~~Verify Clerk free tier~~ — Neon Auth instead (see §2)
- [ ] VLM deploy: build the ZeroGPU Space once local pipeline is stable (HF account must be 30+ days old — create/verify the account NOW so the clock runs)
- [ ] Pick object storage for report files (Cloudflare R2 vs Supabase Storage) at build time
