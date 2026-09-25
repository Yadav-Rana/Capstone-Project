# Sehat Sathi — AI Health-Literacy Companion

> **Capstone Project (MCA)** · Started August 2026
> **One-liner:** Upload messy lab reports and prescriptions over time, log vitals by voice in your own language, and walk into your next doctor visit with a doctor-readable trend summary.

| | |
|---|---|
| **SDG Mapping** | SDG 3 — Good Health and Well-Being |
| **Domains** | Computer Vision (OCR/Document AI) + Generative AI + NLP + Full-Stack + Healthcare Technology |
| **Target user** | Patients (esp. low health-literacy, Tier-2/3 India) managing chronic conditions or recurring lab work; family caregivers |
| **AI budget** | ₹0 — Gemini free tier + open-weight models (see stack) |
| **Explicitly NOT** | A diagnosis tool, symptom checker, or medical advice system. It is a **health-literacy and record-keeping tool**. |

---

## 1. The Problem (evidence-backed)

- Viewing lab results is the **single most-used patient-portal feature**, yet patients routinely can't interpret them. ~Two-thirds of patients get no explanation of their results; **46% search online** to understand them. ([JMIR 2020](https://www.jmir.org/2020/12/e18725/), [JAMIA Open](https://academic.oup.com/jamiaopen/article/8/2/ooaf009/8092606))
- Low health literacy/numeracy correlates with poor comprehension of lab values — documented as a **patient-safety issue**. ([JALM](https://academic.oup.com/jalm/article/8/6/1133/7263945))
- India-specific: prescription-comprehension gaps documented ([PMC study, Eastern India](https://pmc.ncbi.nlm.nih.gov/articles/PMC12236393/)); self-medication prevalence **60–86%** with poor risk awareness; 22 official languages vs English-dominant medical documents.
- Patients with chronic conditions accumulate reports from **different labs with different formats** — nobody helps them see the trend.

## 2. What Already Exists (competitive landscape — be honest in the proposal)

| Product / Work | What it does | What it does NOT do |
|---|---|---|
| [Docus AI](https://docus.ai/lab-test-interpretation) | Upload lab PDF → AI interpretation, patient-friendly + doctor-ready reports | Single-report, one-shot; no longitudinal tracking; English; paid |
| [Bharat Health Setu](https://bharathealthsetu.com) | Explains uploaded medical docs in 6 Indian languages, chat Q&A | One-shot explanation; no trends, no voice logging, no verify-correct loop |
| [ReportSaathi](https://reportsaathi.com) | Flags abnormal values, Hindi/Bengali summaries | Same — single report only |
| LabTestChecker, Wizey, Hathr.ai | AI lab-report analysis | Single-report; Western markets |
| Tata 1mg (internal) | Lab-report digitization/parameter normalization ([writeup](https://medium.com/1mgofficial/lab-reports-digitization-b579b4b7caf7)) | Internal tooling; consumer explanation is via paid human consults |
| BeatO, Sugar.fit, Fitterfly, Wellthy | Chronic-care programs (diabetes/HTN), some vernacular (Wellthy: Hindi/Kannada) | Paid coaching programs; app-literate users; no report-explainer, no voice-first logging |
| Medisafe, MyTherapy | Med reminders, missed-dose flags, interaction checks, vitals logging | Text-first, English/Western; no Indian vernacular, no report understanding |
| eSanjeevani, IHCI/Simple app | Govt tele-consults & provider-side chronic follow-up | Provider-side; no patient-facing literacy tool |
| ChatGPT (informal use) | People paste lab results into chatbots ([NPR coverage](https://www.gpb.org/news/shots-health-news/2025/09/13/running-your-lab-results-by-chatgpt-heres-what-keep-in-mind)) | No extraction verification, no grounding, no history, hallucination risk |
| Academic: [JMIR 2024 GPT-4 study](https://www.jmir.org/2024/1/e56655), [Lab-AI RAG](https://arxiv.org/html/2409.18986v1) | LLM lab-answer quality studies; RAG personalization | Research only; confirms both promise AND error rates (cite in thesis) |
| Student repos (MedXpert, RAG-LLM-Medical-Reports, [prescription-ocr topic](https://github.com/topics/prescription-ocr)) | OCR + GPT one-shot explainers | No normalization, no trends, no evaluation, no error handling |
| **Phable** (RIP 2024) | Chronic-care management — exactly this space | **Shut down** — cautionary tale: distribution is hard; we are a capstone, not a startup |

## 3. What Does NOT Exist (our contribution — the gap)

1. **Longitudinal cross-lab trend tracking** — normalizing the same test across differently-formatted reports from different Indian labs ("S. Creatinine" vs "Creatinine, Serum" vs "CREAT") and charting it over time. Absent from every consumer tool and student repo found. *This is the technical core of the thesis.*
2. **A visible extract → verify → correct loop** — extraction with confidence display and mandatory user confirmation before any explanation. Almost no existing tool does honest error handling; this directly addresses the top safety risk (silent extraction errors).
3. **Voice-first vernacular vitals/medication logging for low-literacy users** — every incumbent is text-first and app-literate-oriented. Voice logging (Hindi + 1 regional language) that a semi-literate patient or their family can use.
4. **The doctor-ready summary artifact** — a printable/sharable one-page PDF: trend charts + current meds + flagged values, generated from voice-logged + extracted data. Nobody produces a doctor-legible longitudinal summary from data logged by a low-literacy patient.
5. **Measured vernacular quality** — not "we called the translate API" but evaluated faithfulness/readability of Hindi/regional output (competitors ship translation as a checkbox).

## 4. Tech Stack (₹0 AI budget)

### Frontend
- **Next.js (React) as a PWA** — installable on phones, no Play Store friction, one codebase
- **Tailwind CSS** — UI
- **Recharts** — trend visualizations (the 3-year HbA1c chart is the killer demo)
- Big-button, icon-heavy, voice-first UI patterns for low-literacy accessibility

### Backend
- **Python 3.11+ / FastAPI** — auto OpenAPI docs (useful for viva)
- **PostgreSQL** — users, reports, extracted values, medications, vitals logs
- **Background tasks** — FastAPI BackgroundTasks first; upgrade to Celery+Redis only if needed

### AI Layer (all free)
| Job | Tool | Notes |
|---|---|---|
| PDF text extraction | **pdfplumber** | First pass for digital PDFs — free, instant, exact |
| Scanned/photo extraction | **Gemini Flash (free tier, vision)** | Multimodal; understands "13.2 = hemoglobin, range 13–17" semantically |
| Open-weight fallback | **Qwen2.5-VL via Ollama** | Vendor-independence + privacy-first story for thesis |
| Explanation engine | **Gemini Flash free tier** | Template-constrained, grounded in vetted glossary (MedlinePlus-style content) — never free generation |
| Test-name normalization | **LOINC mapping + LLM-assisted aliasing** | The thesis meat; manual verification set |
| Speech-to-text | **Whisper (local)** or **Bhashini API** (free govt) | Hindi + English + 1 regional language |
| Translation | **IndicTrans2** (open weights, 22 languages) | Evaluate output quality, don't just ship it |
| Drug normalization | **RxNorm API** (free, active) | NOT the NLM interaction API — discontinued Jan 2024 |
| Drug interactions | **DDInter 2.0** (free download) + ONC high-priority list | Label as "basic checks only"; DrugBank needs a license — avoid |
| Embeddings (if RAG) | **sentence-transformers / BGE, local** | Never pay for embeddings |
| Text-only LLM offload | **Groq free tier (Llama 3.x)** | Explanation-assembly and alias-suggestion calls go here, saving Gemini quota for vision |

### 4a. Document Ingestion — how scanned PDFs are actually handled

"PDF" hides three very different inputs. The pipeline detects which one it has **per page**, not per file (real reports mix digital pages with scanned stamps/annexures):

1. **Detection (free, instant):** open with **PyMuPDF** (`fitz`) → `page.get_text()`. If a page yields < ~50 chars of text, it has no text layer → treat as scanned. (PyMuPDF over pdf2image because pdf2image needs Poppler installed separately on Windows.)
2. **Digital page** → pdfplumber table/text extraction. No LLM call at all. ₹0, exact.
3. **Scanned page / photo** → render page to image with PyMuPDF at ~150–200 DPI, then preprocess with **OpenCV/Pillow**: grayscale, auto-rotate/deskew, contrast normalize, downscale so the longest side ≈ 1288px (Gemini bills vision by 258-token tiles — a full-res 300 DPI scan wastes 5–10× tokens for zero accuracy gain).
4. **One page = one Gemini vision request** with a strict JSON `response_schema` (structured output). Never send a whole multi-page PDF in one call — it burns TPM, and a mid-response error loses everything instead of one page.
5. **Local fallback chain:** if quota is exhausted or the user opts out of cloud → **Qwen2.5-VL via Ollama** (slower, runs overnight); pure-text scans can also go through **PaddleOCR/Tesseract** (free, local, no rate limit) with lower table-structure accuracy — this is a measured comparison in the eval chapter, not just a fallback.

### 4a.1 Handwritten content — the "nothing missed, nothing added" pipeline

Scope: lab reports are almost always printed; handwriting enters via **prescriptions** and margin notes. Fully handwritten lab reports = out of scope (stated limitation). For the handwritten path, naive image chunk-and-stitch is rejected — blind tiles slice words and lose line context. Instead, four gates:

| Gate | Mechanism |
|---|---|
| **Evidence** | Every extraction call must return per-item **bounding box + confidence** (Gemini supports box output). No box → item rejected. Invented items have no pixels to point at. |
| **Chunking (only when needed)** | Full page first; if dense/low-confidence → split by **detected text lines** (OpenCV projection profile), ~15–20% overlap. Stitch = merge by box coordinates, dedupe overlap by position + fuzzy text match. |
| **Completeness audit** (nothing missed) | (a) Independent counting pass ("how many line items on this page?") vs items extracted; (b) local OCR (PaddleOCR/Tesseract) as text *detector* — any text region with no overlapping extracted item → flagged "possibly missed area", crop shown to user. |
| **Hallucination audit** (nothing added) | Crop must contain ink (pixel check); printed text cross-checked against local OCR; handwritten drug names **never accepted as free text** — fuzzy-matched against RxNorm + Indian brand list, user picks from top-3 candidates. |

Final gate: the **verify screen shows each field side-by-side with its cropped image region** — the user confirms against the actual pixels, not from memory. (This evidence-based verify UI is itself a contribution; write it up.)

**Whisper licensing note:** Whisper is open-source (**MIT license**) — local weights, zero cost forever. Use the **faster-whisper** runtime; `small`/`medium` run on laptop CPU for short voice notes (`medium` is better for Hindi). Do NOT confuse with OpenAI's hosted Whisper API ($0.006/min) — never used. Bhashini remains the free comparison/backup for Indic ASR.

### 4b. Gemini Free-Tier Survival Plan (rate limits + context)

Known limits (verify at build time — Google changes these): free tier is **Flash/Flash-Lite only** now (Pro moved behind billing, May 2026). Flash ≈ **10–15 RPM / 250K–1M TPM / ~1,000–1,500 requests/day**; daily quota resets midnight Pacific.

> **Measured 2026-08-15 (vlm step 6):** the real free-tier cap is now **20 requests/day per model** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, hit live on `gemini-3.7-flash`; docs no longer publish numbers). That is ~2 ten-page reports/day — the RPD row below no longer holds. Consequences: the quota is **per model**, so spreading across the Flash variants (3.5/3.6/3.7, lite) multiplies the daily budget a few ×; caching and pre-generation stop being optimizations and become the difference between working and not; and the **open-weight engines are effectively the volume path, with Gemini as the precision path** — the reverse of the original routing. Quality-wise Gemini earns the precision role: 0.992 recall / 1.0 grounding / 12-of-12 contract-valid on the vlm mini-benchmark, far ahead of both Qwen engines.

| Threat | Design answer |
|---|---|
| RPM (burst) | Single-worker queue with a **token bucket pinned below the limit (e.g. 8 RPM)**; jobs get a status row in Postgres; UI shows "processing, ~N min" instead of spinning. On 429 → exponential backoff honoring `retry-after`. |
| RPD (daily cap) | A 10-page scanned report = 10 requests → even 1,000 RPD supports ~100 reports/day, far beyond capstone scale. Track daily usage in DB; at ~80% quota, new jobs auto-route to the Ollama overnight path instead of failing. |
| Wasted repeat calls | **Cache by file hash (SHA-256) per page** — re-uploading the same report costs 0 requests. Extraction results are stored, never recomputed. |
| Explanation calls eating quota | Explanations for the **top ~30 tests are pre-generated once** from the vetted glossary and stored (per language) — the per-report LLM call only assembles/personalizes, and it goes to **Groq (text-only, separate free quota)**, not Gemini. Gemini quota is reserved for vision. |
| TPM / context exhaustion | Stateless single-turn calls only — **no chat-history accumulation**; page-by-page images (never the full document); RAG sends the 2–3 relevant glossary entries, never the whole glossary; `response_schema` keeps outputs compact. A preprocessed page ≈ 1–2K tokens in, so 250K TPM is never the binding constraint — RPM is. |
| Demo day | Pre-run and cache every demo report the night before; live upload demo uses a 1–2 page report (well under any limit); Ollama laptop fallback if the venue network/quota fails. |

**What we do NOT do:** rotate multiple API keys (ToS violation — an examiner asking "how did you handle rate limits" should hear *queue + cache + local fallback*, which is an architecture answer, not a hack).

### 4c. Token Budget (estimated per operation)

Gemini bills images at **258 tokens per 768×768 tile** (≤384px both dims = flat 258). Our ~1288px preprocessed page ≈ 2×2 tiles ≈ **1,032 tokens**.

| Operation | Input tokens | Output tokens | Requests | Notes |
|---|---|---|---|---|
| Digital PDF page (pdfplumber) | 0 | 0 | 0 | No LLM at all |
| Scanned page vision extraction | ~1,400–1,600 (1,032 image + 300–500 prompt/schema) | ~400–800 (JSON, ~20 tests) | 1 | ≈ **2K total/page** |
| 10-page scanned report | ~15K | ~6K | 10 | ≈ 20K tokens; cached forever after |
| Prescription photo | ~1,300 | ~200–400 | 1 | Fewer fields than lab page |
| Explanation assembly | ~1,000 (2–3 glossary entries + values + template) | ~500 | 1 | **Routed to Groq, not Gemini**; top-30 pre-generated = 0 |
| Voice log parse ("aaj sugar 140 tha") | ~100 | ~50 | 1 | Whisper ASR itself is local = 0; parse can also be regex-first |
| Doctor-ready PDF | ~0 | ~0 | 0 | Assembled from DB + template, no LLM needed |
| LOINC alias suggestion (rare, Month 3) | ~300 | ~100 | 1 | Only for unseen test names; result cached to alias table |

**How the quota actually works — it is NOT a token pool that refills:**
- **RPM/TPM** = rolling per-minute windows. Hit it → wait ≤60s. TPM 250K vs our ~2K/call means RPM (10–15) is always the binding limit, never tokens.
- **RPD** (~1,000–1,500 requests/day, Flash) = the real daily ceiling. Resets **at midnight Pacific = 12:30 PM IST** (1:30 PM IST Nov–Mar). Nothing comes back gradually — blow it at 11 AM IST and you wait ~1.5 hrs; blow it at 2 PM IST and you wait till next afternoon.
- **Effective daily capacity:** 1,000 req × ~2K tokens ≈ 2M tokens/day ≈ **~100 ten-page scanned reports/day** — capstone-scale headroom is ~50×.

### Infra (all free tiers)
- **Vercel** — frontend hosting
- **Railway / Render** — FastAPI + Postgres
- **Google Colab** — any fine-tuning experiments
- **Request queue with retry/backoff** around Gemini calls — free-tier rate limits must never crash a demo

## 5. How It Works (system flow)

```mermaid
flowchart TD
    A[User uploads lab report<br/>PDF or photo] --> B{Text layer?<br/>checked per page}
    B -- yes --> C[pdfplumber extraction]
    B -- no/scan --> D2[Preprocess: deskew,<br/>downscale ~1288px] --> D[Gemini Flash vision<br/>1 page = 1 queued request]
    C --> E[Structured values:<br/>test, value, unit, ref range]
    D --> E
    E --> F[Unit sanity checks +<br/>confidence scoring]
    F --> G[**VERIFY & CORRECT screen**<br/>user confirms every value]
    G --> H[Test-name normalization<br/>LOINC + alias mapping]
    H --> I[(PostgreSQL<br/>longitudinal store)]
    I --> J[Trend charts across<br/>reports & labs]
    I --> K[Glossary-grounded explanation<br/>in English/Hindi/regional]
    V[Voice logging:<br/>vitals, meds, symptoms] --> W[Whisper/Bhashini ASR] --> I
    M[Medication list] --> N[RxNorm normalize] --> O[DDInter basic<br/>interaction check] --> I
    J --> P[**Doctor-ready PDF summary**<br/>trends + meds + flags]
    K --> Q[Patient view:<br/>plain-language, disclaimered]
```

Key flow principles:
1. **Nothing is explained until the user verifies the extraction.** The verify-correct screen is a feature, not friction.
2. **Explanations are grounded** — retrieved glossary content, template-constrained, always citing "the reference range printed on your report."
3. **Every screen carries the disclaimer** — educational tool, not medical advice, consult your doctor.
4. **Voice in → structure out** — "aaj sugar 140 tha" → parsed vital entry (value, type, timestamp) after confirmation.

## 6. Things to Take Care Of (ranked risks)

| # | Risk | Mitigation |
|---|---|---|
| 1 | **Silent extraction errors** (misread decimal → confident wrong explanation) | Mandatory verify-correct UI, confidence display, unit sanity checks (creatinine 130 mg/dL = impossible → flag) |
| 2 | **Diagnosing instead of explaining** | Output templates forbid disease claims; "above the range printed on your report" phrasing; disclaimers everywhere. Keeps us outside CDSCO medical-device scope |
| 3 | **Handwritten prescriptions** (SOTA ~81% exact-match; wrong drug name = safety hazard) | Scope: printed/digital prescriptions supported; handwritten = best-effort + mandatory fuzzy-match confirmation against drug list. Stated limitation, not hidden |
| 4 | **LLM hallucination on medical content** | Glossary grounding, refusal on low confidence, measured error rate in evaluation (cite JMIR 2024: even GPT-4 errs) |
| 5 | **Privacy / DPDP Act** (health data is sensitive; Gemini free tier may train on inputs) | **Anonymization step in the pipeline before any API call** (strip names/IDs — it's a feature); demo with anonymized + synthetic reports; consent screen; local-model fallback documented |
| 6 | **Free-tier rate limits / quota exhaustion** | Full plan in §4b: token-bucket queue below RPM limit, per-page hash caching, pre-generated explanations, Groq offload for text, auto-route to Ollama at 80% daily quota, pre-cached demo |
| 7 | **Scope creep** | NO symptom checker, NO diet plans, NO doctor booking. The verify loop + normalization + trends IS the project |
| 8 | **Cross-lab normalization is hard** | Start with top ~30 common tests (CBC, lipid, HbA1c, LFT, KFT, thyroid); LOINC + curated alias table + LLM fallback with manual review |

## 7. Build Plan (4 months)

### Month 1 — Extraction Pipeline
- [ ] Collect 50–100 real anonymized lab reports (family/friends/own; multiple labs, mix of digital PDFs and phone photos)
- [ ] Upload flow → pdfplumber path + Gemini-vision path
- [ ] Structured output: {test, value, unit, ref_low, ref_high, date, lab}
- [ ] Unit sanity checks + confidence scoring
- [ ] **Verify & correct UI**
- **Milestone:** messy PDF in → user-confirmed structured table out

### Month 2 — Explanation + Safety Layer
- [ ] Curate vetted glossary (MedlinePlus-style) for top ~30 tests
- [ ] Grounded explanation engine (template-constrained Gemini)
- [ ] Out-of-range flagging (against report's own printed ranges)
- [x] Disclaimers, consent screen, anonymization step (2026-09-25, PLAN §11: OCR-based masking before every Gemini call, versioned consent enforced server-side)
- [ ] Vernacular output: Hindi (+1 regional) via IndicTrans2
- **Milestone:** report in → grounded plain-language Hindi explanation out, with citations

### Month 3 — The Differentiators
- [ ] Test-name normalization (LOINC + alias table) across labs
- [ ] Longitudinal store + trend charts
- [ ] Voice logging (Whisper/Bhashini): vitals + medications, with confirmation step
- [ ] RxNorm + DDInter basic interaction check
- [ ] **Doctor-ready PDF summary generator**
- **Milestone:** 5 messy PDFs from 3 labs → one 3-year trend chart + printable doctor summary

### Month 4 — Evaluation + Write-up
- [ ] **Extraction accuracy:** field-level precision/recall on the 50-report benchmark
- [ ] **Explanation quality:** rated by 1–2 doctors/pharmacists
- [ ] **Comprehension study:** 15–30 users, pre/post quiz about their own report + SUS usability score
- [ ] **Vernacular quality:** faithfulness/readability check on Hindi output
- [ ] Thesis, demo video, deployment polish
- **Milestone:** submission-ready project with quantitative results

## 8. Evaluation Design (where capstone marks live)

1. **Extraction benchmark** — 50 reports, hand-labeled ground truth → precision/recall per field; error analysis by report type (digital vs scan vs photo)
2. **Normalization accuracy** — % of test names correctly unified across labs
3. **Explanation quality** — clinician rating (accuracy, safety, helpfulness) on a Likert scale, per JMIR 2024 methodology
4. **User comprehension** — pre/post quiz: "what does this value mean / is it in range / what should you ask your doctor" — the delta is the impact number
5. **Hallucination/refusal audit** — adversarial cases: ambiguous values, missing ranges, unknown tests → system must refuse gracefully, never invent

## 9. Positioning Statements (for proposal & viva)

- *"Docus and Bharat Health Setu explain one report; we track a life of reports."*
- *"Our contribution is not the explainer — it's grounded extraction with human verification, cross-lab normalization, and the doctor-ready artifact."*
- *"The system never diagnoses. It says what the report says, in words the patient understands, and shows the doctor what happened between visits."*
- Acknowledge the crowded space upfront — cite Docus, Bharat Health Setu, ReportSaathi — then state the gap. Examiners respect honesty over false novelty claims.

## 10. Decisions Log

| Date | Decision | Why |
|---|---|---|
| 2026-08-03 | Chose Health Companion over Scheme Navigator & Scam Detector | Highest practicality (9/10), strongest demo, best domain mix for profile |
| 2026-08-03 | Merged voice-logging differentiator from "VaidyaSetu" idea | Verification showed chronic-care apps exist (BeatO, Fitterfly) but none do voice-first low-literacy logging + doctor summary |
| 2026-08-03 | Gemini free tier + open weights, ₹0 AI budget | Budget constraint; free tier suffices at demo scale; adds privacy-first/vendor-independent narrative |
| 2026-08-03 | Handwritten Rx scoped to best-effort + confirmation | SOTA ~81% exact match; wrong drug name is a safety hazard |
| 2026-08-03 | Per-page text-layer detection (PyMuPDF) + page-by-page vision calls | Real reports mix digital and scanned pages; per-page calls survive rate limits and partial failures |
| 2026-08-03 | Quota strategy: queue below RPM + hash cache + Groq text offload + Ollama fallback at 80% RPD | Gemini free tier is now Flash-only (~10–15 RPM, ~1,000–1,500 req/day); no API-key rotation (ToS) |
| 2026-08-03 | Handwritten path: box-grounded extraction + line-aware chunking + dual audits + crop-vs-value verify UI (§4a.1) | Blind tile chunk-and-stitch slices words and invites seam duplicates; bounding-box evidence is what actually guarantees "nothing missed, nothing added" |
| 2026-08-20 | **Voice slice ordering: after backend is complete, BEFORE frontend.** ASR runs as its own component (`asr/`, own docker stack) behind an `ASREngine` interface: WhisperEngine (faster-whisper, local — dev + demo) first, BhashiniEngine for the hosted deployment; parse+confirm stays in the backend (`POST /vitals/voice` returns a candidate, separate confirm commits it). Owner is registering for the Bhashini API key meanwhile | faster-whisper `medium` (the Hindi-capable one) needs ~2-3 GB RAM — doesn't fit Render/Railway free tiers, so hosted defaults to Bhashini while the interface keeps Whisper first-class; same proven engine-swap pattern as extraction (Gemini/stub). Frontend then builds against the full API surface incl. voice, in one pass |
| 2026-08-20 | **Revision: Bhashini-only for ASR, no Whisper build.** Verified bhashini.gov.in (MeitY/ULCA) is free for PoC use - which covers all capstone scope (dev + eval + demo, nobody charged). Beware the unrelated private company bhashini.ai (paid). Whisper is NOT built unless Bhashini proves not-free or unreliable; the ASREngine interface keeps that door open without redesign | Cuts scope: no faster-whisper runtime, no GB-scale weights, no separate heavy `asr/` container to maintain; ASR becomes a thin API client the backend can host itself. Condition: Bhashini must stay genuinely free for our use |
| 2026-08-22 | **Frontend started before the voice slice** (owner call while the Bhashini ULCA registration is pending): Next.js 16 + Tailwind 4 + TanStack Query, Neon Auth via `@neondatabase/auth/next` (first-party cookie session, JWT bearer to the API), button-first home, report viewer with evidence boxes. Browser E2E (Playwright, mobile + desktop) is the acceptance gate, local-only like the backend suite | The API surface for reports is stable and verified (93 backend checks); waiting on a third party would idle the project. The voice screen is a placeholder tile until `POST /vitals/voice` exists |
| | *(add decisions as we go)* | |

## 11. Open Questions / TODO

- [ ] Pick the third language (after English + Hindi) — based on your region?
- [ ] Project name — "Sehat Sathi" is a placeholder; check for collisions before finalizing
- [ ] Find 1–2 doctors/pharmacists willing to rate explanations (Month 4 dependency — start asking early)
- [ ] Decide college-specific deliverables (SRS format? IEEE paper? specific diagram standards?)
