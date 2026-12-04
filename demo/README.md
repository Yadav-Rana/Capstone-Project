# Demo reports

Nine lab reports (plus a second phone photo) for demos, screenshots and walkthroughs. **Every person,
lab, doctor, ID, phone number and address is invented** - no real report
was used. Numbers are plausible for the story each patient tells.

Regenerate with `backend/.venv/Scripts/python.exe demo/make_reports.py`;
`--check` parses every PDF the way the app does and confirms every row is
found and mapped to a LOINC code (the last run: 9/9 files, 100 % of rows).

## The files (`demo/reports/`)

| # | File | Patient | What it shows |
|---|------|---------|---------------|
| 01 | `01_ramesh-kumar_2026-01-12_punjab-diagnostic.pdf` | Ramesh Kumar, 52 M | Full panel (CBC, sugar, lipids, KFT, LFT), 2 pages. Fasting sugar 118, HbA1c 6.1, LDL 141 - the first warning. |
| 02 | `02_ramesh-kumar_2026-05-20_metro-path.pdf` | Ramesh Kumar | A **different lab** (other names: "Creatinine, Serum", "Urea") four months later, worse: HbA1c 6.4, LDL 152. Shows cross-lab grouping on Trends. |
| 03 | `03_ramesh-kumar_2026-09-10_punjab-diagnostic.pdf` | Ramesh Kumar | After lifestyle changes: HbA1c 5.9, LDL 118, SGPT back in range. Three points on every sugar and lipid line. |
| 04 | `04_simran-kaur_2026-03-05_metro-path.pdf` | Simran Kaur, 34 F | Iron-deficiency anaemia: Hb 9.8, MCV 72, ferritin 8, B12 190, vitamin D 14. Many "below printed range" flags and glossary "low" paragraphs. |
| 05 | `05_simran-kaur_2026-08-22_metro-path.pdf` | Simran Kaur | On treatment: Hb 11.6, ferritin 34, vitamin D 31. Lines that climb. |
| 06 | `06_harjeet-singh_2026-02-18_citycare.pdf` | Harjeet Singh, 61 M | Kidney disease: creatinine 1.6, urea 48, potassium 5.2, eGFR 46; TSH 6.8. Hospital-style layout. |
| 07 | `07_harjeet-singh_2026-07-30_citycare.pdf` | Harjeet Singh | Worsening kidney values plus a new finding: HbA1c 7.2. Feeds the heart and sugar precaution cards once the profile is filled. |
| 08 | `08_ramesh-kumar_2026-09-10_phone-photo.jpg` | Ramesh Kumar | **A phone photo** of report 03 (tilted, warm, JPEG). No text layer, so it goes through consent -> masking -> Gemini. "Show what was sent" shows the name, age, UHID, doctor, mobile and address painted over. |
| 09 | `09_aarav-mehta_2026-09-02_punjab-diagnostic_dengue.pdf` | Aarav Mehta, 27 M | Dengue panel: platelets 82,000 (Indian grouping), WBC 3,200, NS1 **POSITIVE** as a qualitative row - the parser's stated limit (not read as a value), never a wrong number. |
| 10 | `10_harjeet-singh_2026-07-30_phone-photo.jpg` | Harjeet Singh | **A phone photo** of report 07 (same tilt/warm/JPEG treatment as 08), for a live AI read on an account that has never seen it. First read 2026-12-04: 18/18 values exact via the backup model. Made with `phone_photo()` from `make_reports.py`; not produced by `write_all()`. |

## A demo that tells the story (about ten minutes)

1. **Sign in** (a fresh account: language screen, then the consent notice -
   read the masking example, tap *I agree*).
2. **Upload 01** - it is read on the server at once (text layer, no AI).
   Open the report, tap a value, *Looks right*, then *What does this mean?*
   on **HbA1c**: the description first, the comparison with the printed
   range only after checking. *Confirm the remaining* values.
3. **Upload 02 and 03**, confirm all. **Trends**: HbA1c, LDL and fasting
   sugar as one line each across two labs and three dates; *Show as table*;
   *About this test*.
4. **Profile**: year of birth 1974, male, 172 cm / 84 kg, waist 98 cm, no
   smoking, activity no, vegetables no, family diabetes "parent". Back on
   Trends the **precaution cards** compute (bands only, never a number).
5. **Speak**: "sugar 132 and BP is 138 over 88" -> two candidates, save
   both. The blood-pressure card wakes up.
6. **Doctor**: the one-page summary - flagged latest values, latest vs
   previous, logged readings, reports included. *Print or save as PDF*.
7. **Upload 08** (the photo): *Read this page with AI* -> the page is
   masked, sent, read; toggle **Show what was sent**. Then *Not now* on the
   consent screen from Profile and try another photo: the panel asks for
   consent instead of reading.
8. **Upload 04 and 05** on a second account for the anaemia story, or **09**
   to show the qualitative-row limit and the Indian number grouping.

## Notes

- Reports 01-07 and 09 carry a real text layer: the app never sends them
  anywhere. Only 08 leaves the server, masked, and only with consent.
- The same person's reports must be uploaded to the same account for
  Trends to join them; the app does not read patient names (it masks them).
- `_preview_*.png` files are scratch renders and are not part of the set.
