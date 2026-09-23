# Glossary content (`glossary-v1`)

Plain-language explanations for every test in `app/loinc.py`'s catalogue
(54 codes), in English, Hindi and Punjabi. This folder is **content**: the
Python only loads, validates and serves it, and no language model ever
touches what a patient reads.

## Files

| File | What |
|---|---|
| `data/en.json` | The reference text, one object per LOINC code, six fields each (below). Written in-house from the MedlinePlus pages in `sources.json`. |
| `data/hi.json`, `data/pa.json` | Translations. Same codes, same fields, same order - the loader refuses to start otherwise. |
| `data/sources.json` | Per code, the MedlinePlus (NLM) page(s) the entry was written from. Every URL was fetched and answered 200 on 2026-09-23. |

## Fields

| Field | Content rule |
|---|---|
| `name` | The test's name as patients and reports use it in that language. |
| `what` | What the test measures, one to three short sentences. |
| `why` | Why it is commonly ordered. |
| `high` | What a result **above the range printed on the report** can go with. |
| `low` | The same for **below**. When a low value is not meaningful, say so ("not usually a concern"). |
| `affects` | Everyday, non-disease things that move the result (fasting, dehydration, exercise, medicines, pregnancy, sample handling). |

## Writing rules

1. **Grounded.** Every statement comes from the cited MedlinePlus page(s). Two
   additions for the Indian context (dengue under platelets, Gilbert's
   syndrome under bilirubin) cite their own MedlinePlus pages.
2. **Never a diagnosis.** "Can be seen with", "is typical of", "most often",
   "rarely" - never "you have". The doctor decides; the UI adds that line and
   the disclaimer once, so the entries do not repeat it.
3. **No numbers.** No thresholds or target values: the app compares each value
   only with the range printed on that report, which differs by lab.
4. **No advice** beyond what the source says about preparation (fasting) and
   sample handling. No diet plans, no treatment.
5. **Plain language.** Short sentences, everyday words, loanwords over formal
   terms in Hindi and Punjabi (the same register as the UI dictionaries).
6. **Translations do not add or drop claims.** A translated field must carry
   the same hedges as the English.

## Checks

`app/glossary/__init__.py` validates at import: every catalogue code in
every language, no unknown code, no empty field, no unknown field, a
MedlinePlus source for every code. `backend/tests/glossary_api.py`
(local) covers the API and the verify-before-explain gate.

Hindi and Punjabi text: reviewed by the owner (native speaker) - see the
worklog for the date.
