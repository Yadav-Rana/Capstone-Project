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

### Infra (all free tiers)
- **Vercel** — frontend hosting
- **Railway / Render** — FastAPI + Postgres
- **Google Colab** — any fine-tuning experiments
- **Request queue with retry/backoff** around Gemini calls — free-tier rate limits must never crash a demo

## 5. How It Works (system flow)

```mermaid
flowchart TD
    A[User uploads lab report<br/>PDF or photo] --> B{Digital PDF?}
    B -- yes --> C[pdfplumber extraction]
    B -- no/scan --> D[Gemini Flash vision extraction]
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
| 6 | **Free-tier rate limits** | Request queue + retry/backoff; batch jobs run overnight; pre-cache demo-day examples |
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
- [ ] Disclaimers, consent screen, anonymization step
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
| | *(add decisions as we go)* | |

## 11. Open Questions / TODO

- [ ] Pick the third language (after English + Hindi) — based on your region?
- [ ] Project name — "Sehat Sathi" is a placeholder; check for collisions before finalizing
- [ ] Find 1–2 doctors/pharmacists willing to rate explanations (Month 4 dependency — start asking early)
- [ ] Decide college-specific deliverables (SRS format? IEEE paper? specific diagram standards?)
