"""Demo lab reports - fictional people, plausible numbers, real formats.

Generates `demo/reports/`: seven digital PDFs (a real text layer, so the
app reads them on its own server with zero model calls), one phone-style
scan of a report (goes through masking + Gemini, needs consent) and one
messy two-column dengue panel with a qualitative row (shows the parser's
stated limits). Three patients, each with a story across dates so the
trends, precaution cards and doctor summary have something to say.

Every name, ID, phone and address here is invented. No real person, lab
or report was used.

Run (from the repo root, backend venv):
    backend/.venv/Scripts/python.exe demo/make_reports.py          # write files
    backend/.venv/Scripts/python.exe demo/make_reports.py --check  # parse them like the app does
"""

import io
import os
import sys
from dataclasses import dataclass, field

import pymupdf
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "reports")
BACKEND = os.path.join(os.path.dirname(HERE), "backend")

# --------------------------------------------------------------- content
@dataclass
class Lab:
    name: str
    line2: str
    line3: str
    colour: tuple[float, float, float]
    style: str = "table"          # table | compact


@dataclass
class Patient:
    name: str
    age_sex: str
    uhid: str
    ref_by: str
    mobile: str
    address: str


@dataclass
class Row:
    name: str
    value: str
    unit: str
    ref: str
    flag: str = ""


@dataclass
class Section:
    title: str
    rows: list[Row]


@dataclass
class Report:
    file: str
    lab: Lab
    patient: Patient
    collected: str
    reported: str
    sections: list[Section]
    notes: list[str] = field(default_factory=list)
    two_column: bool = False


PUNJAB = Lab("PUNJAB DIAGNOSTIC CENTRE", "Model Town Extension, Ludhiana - 141002 (Punjab)",
             "Ph. 0161-2401234  |  NABL accredited laboratory", (0.16, 0.36, 0.55))
METRO = Lab("METRO PATH LABS", "SCO 14, Sector 22-C, Chandigarh - 160022",
            "Mob. 98765 43210  |  e-mail: reports@metropathlabs.example", (0.45, 0.16, 0.16), "compact")
CITYCARE = Lab("CITYCARE HOSPITAL - DEPARTMENT OF PATHOLOGY", "G.T. Road, Jalandhar - 144001",
               "Ph. 0181-2222333  |  24x7 Emergency Laboratory", (0.12, 0.42, 0.30))

RAMESH = Patient("RAMESH KUMAR", "52 Y / M", "PDC-2026-014532", "Dr. Anjali Verma (MD Medicine)",
                 "98140 12345", "H.No. 214, Street 3, Sarabha Nagar, Ludhiana")
SIMRAN = Patient("SIMRAN KAUR", "34 Y / F", "MPL-88214", "Dr. Harpreet Gill (Gynaecology)",
                 "98720 55667", "Flat 3B, Sunny Enclave, Kharar")
HARJEET = Patient("HARJEET SINGH", "61 Y / M", "CCH-IP-40911", "Dr. Vikram Sethi (Nephrology)",
                  "94170 88990", "Village Kartarpur, Dist. Jalandhar")
AARAV = Patient("AARAV MEHTA", "27 Y / M", "PDC-2026-019877", "Dr. Neeraj Bhatia (Physician)",
                "99150 44332", "Sector 39-A, Chandigarh")


def cbc(hb, hb_flag, tlc, tlc_flag, plt, plt_flag, rbc, pcv, mcv, mcv_flag, mch, mchc, rdw, neut, lymph, eos, mono, esr, esr_flag=""):
    return Section("HAEMATOLOGY - COMPLETE BLOOD COUNT", [
        Row("Haemoglobin", hb, "g/dL", "13.0 - 17.0", hb_flag),
        Row("Total Leucocyte Count", tlc, "/cumm", "4000 - 11000", tlc_flag),
        Row("Platelet Count", plt, "/cumm", "1,50,000 - 4,50,000", plt_flag),
        Row("RBC Count", rbc, "million/cumm", "4.5 - 5.5"),
        Row("Packed Cell Volume (PCV)", pcv, "%", "40 - 50"),
        Row("MCV", mcv, "fL", "80 - 100", mcv_flag),
        Row("MCH", mch, "pg", "27 - 32"),
        Row("MCHC", mchc, "g/dL", "32 - 36"),
        Row("RDW", rdw, "%", "11.5 - 14.5"),
        Row("Neutrophils", neut, "%", "40 - 75"),
        Row("Lymphocytes", lymph, "%", "20 - 45"),
        Row("Eosinophils", eos, "%", "1 - 6"),
        Row("Monocytes", mono, "%", "2 - 10"),
        Row("ESR (Westergren)", esr, "mm/hr", "0 - 15", esr_flag),
    ])


def sugar(fbs, fbs_flag, ppbs, ppbs_flag, hba1c, hba1c_flag):
    return Section("BIOCHEMISTRY - BLOOD SUGAR", [
        Row("Fasting Blood Sugar", fbs, "mg/dL", "70 - 100", fbs_flag),
        Row("Post Prandial Blood Sugar (2 hrs)", ppbs, "mg/dL", "70 - 140", ppbs_flag),
        Row("HbA1c (Glycated Haemoglobin)", hba1c, "%", "4.0 - 5.6", hba1c_flag),
    ])


def lipids(tc, tc_flag, tg, tg_flag, hdl, hdl_flag, ldl, ldl_flag, vldl):
    return Section("BIOCHEMISTRY - LIPID PROFILE", [
        Row("Total Cholesterol", tc, "mg/dL", "< 200", tc_flag),
        Row("Triglycerides", tg, "mg/dL", "< 150", tg_flag),
        Row("HDL Cholesterol", hdl, "mg/dL", "> 40", hdl_flag),
        Row("LDL Cholesterol", ldl, "mg/dL", "< 100", ldl_flag),
        Row("VLDL Cholesterol", vldl, "mg/dL", "5 - 40"),
    ])


def kft(creat, creat_flag, urea, urea_flag, uric, uric_flag, na, k, k_flag, ca, egfr=None, egfr_flag=""):
    rows = [
        Row("Serum Creatinine", creat, "mg/dL", "0.6 - 1.2", creat_flag),
        Row("Blood Urea", urea, "mg/dL", "15 - 40", urea_flag),
        Row("Uric Acid", uric, "mg/dL", "3.5 - 7.2", uric_flag),
        Row("Sodium", na, "mmol/L", "136 - 145"),
        Row("Potassium", k, "mmol/L", "3.5 - 5.1", k_flag),
        Row("Calcium", ca, "mg/dL", "8.5 - 10.5"),
    ]
    if egfr:
        rows.append(Row("eGFR (CKD-EPI)", egfr, "", "60 - 120", egfr_flag))  # unit omitted, as many labs print it
    return Section("BIOCHEMISTRY - KIDNEY FUNCTION", rows)


def lft(bili_t, bili_flag, bili_d, sgot, sgot_flag, sgpt, sgpt_flag, alp, prot, alb):
    return Section("BIOCHEMISTRY - LIVER FUNCTION", [
        Row("Total Bilirubin", bili_t, "mg/dL", "0.3 - 1.2", bili_flag),
        Row("Direct Bilirubin", bili_d, "mg/dL", "0.0 - 0.3"),
        Row("SGOT (AST)", sgot, "U/L", "0 - 40", sgot_flag),
        Row("SGPT (ALT)", sgpt, "U/L", "0 - 41", sgpt_flag),
        Row("Alkaline Phosphatase", alp, "U/L", "40 - 130"),
        Row("Total Protein", prot, "g/dL", "6.0 - 8.3"),
        Row("Albumin", alb, "g/dL", "3.5 - 5.2"),
    ])


def thyroid(tsh, tsh_flag, ft4="1.1", ft3="3.0"):
    return Section("IMMUNOASSAY - THYROID PROFILE", [
        Row("TSH", tsh, "uIU/mL", "0.4 - 4.2", tsh_flag),
        Row("Free T4", ft4, "ng/dL", "0.8 - 1.8"),
        Row("Free T3", ft3, "pg/mL", "2.3 - 4.2"),
    ])


REPORTS = [
    # --- Ramesh Kumar, 52: prediabetes found in January, worse by May,
    #     turned around by September after lifestyle changes.
    Report("01_ramesh-kumar_2026-01-12_punjab-diagnostic.pdf", PUNJAB, RAMESH, "12/01/2026 07:40", "12/01/2026 18:10", [
        cbc("14.6", "", "7800", "", "2,35,000", "", "4.9", "44", "89", "", "29.5", "33.2", "13.1", "58", "32", "3", "6", "12"),
        sugar("118", "H", "168", "H", "6.1", "H"),
        lipids("214", "H", "178", "H", "38", "L", "141", "H", "36"),
        kft("1.0", "", "28", "", "6.4", "", "140", "4.4", "", "9.3"),
        lft("0.8", "", "0.2", "34", "", "46", "H", "88", "7.1", "4.3"),
    ], ["Fasting sample. Sugar values above the reference range - kindly correlate clinically.",
        "Suggested: repeat HbA1c after 3 months."]),
    Report("02_ramesh-kumar_2026-05-20_metro-path.pdf", METRO, RAMESH, "20/05/2026 08:05", "20/05/2026 14:30", [
        sugar("126", "H", "182", "H", "6.4", "H"),
        lipids("228", "H", "196", "H", "36", "L", "152", "H", "39"),
        Section("BIOCHEMISTRY - KIDNEY", [
            Row("Creatinine, Serum", "1.1", "mg/dL", "0.7 - 1.3"),
            Row("Urea", "31", "mg/dL", "17 - 43"),
        ]),
    ], ["Values in the diabetic range on two occasions - please consult your physician."]),
    Report("03_ramesh-kumar_2026-09-10_punjab-diagnostic.pdf", PUNJAB, RAMESH, "10/09/2026 07:30", "10/09/2026 17:45", [
        cbc("14.9", "", "7200", "", "2,41,000", "", "5.0", "45", "90", "", "29.8", "33.0", "12.9", "56", "34", "3", "5", "9"),
        sugar("104", "H", "146", "H", "5.9", "H"),
        lipids("189", "", "132", "", "44", "", "118", "H", "26"),
        kft("0.9", "", "26", "", "6.0", "", "141", "4.3", "", "9.4"),
        lft("0.7", "", "0.2", "28", "", "31", "", "84", "7.2", "4.4"),
    ], ["Improvement noted compared with the previous report."]),
    # --- Simran Kaur, 34: iron-deficiency anaemia in March, recovering by August.
    Report("04_simran-kaur_2026-03-05_metro-path.pdf", METRO, SIMRAN, "05/03/2026 09:15", "05/03/2026 19:00", [
        Section("HAEMATOLOGY", [
            Row("Haemoglobin", "9.8", "g/dL", "12.0 - 15.0", "L"),
            Row("RBC Count", "4.1", "million/cumm", "3.8 - 4.8"),
            Row("PCV", "31", "%", "36 - 46", "L"),
            Row("MCV", "72", "fL", "80 - 100", "L"),
            Row("MCH", "23.9", "pg", "27 - 32", "L"),
            Row("MCHC", "31.6", "g/dL", "32 - 36", "L"),
            Row("RDW", "17.8", "%", "11.5 - 14.5", "H"),
            Row("Total Leucocyte Count", "6400", "/cumm", "4000 - 11000"),
            Row("Platelet Count", "3,10,000", "/cumm", "1,50,000 - 4,50,000"),
        ]),
        Section("BIOCHEMISTRY & IMMUNOASSAY", [
            Row("Serum Ferritin", "8", "ng/mL", "15 - 150", "L"),
            Row("Serum Iron", "32", "ug/dL", "50 - 170", "L"),
            Row("Vitamin B12", "190", "pg/mL", "200 - 900", "L"),
            Row("Vitamin D (25-OH)", "14", "ng/mL", "30 - 100", "L"),
            Row("TSH", "2.1", "uIU/mL", "0.4 - 4.2"),
            Row("Fasting Blood Sugar", "88", "mg/dL", "70 - 100"),
        ]),
    ], ["Microcytic hypochromic picture - suggestive of iron deficiency. Kindly correlate."]),
    Report("05_simran-kaur_2026-08-22_metro-path.pdf", METRO, SIMRAN, "22/08/2026 08:50", "22/08/2026 18:20", [
        Section("HAEMATOLOGY", [
            Row("Haemoglobin", "11.6", "g/dL", "12.0 - 15.0", "L"),
            Row("RBC Count", "4.4", "million/cumm", "3.8 - 4.8"),
            Row("PCV", "36", "%", "36 - 46"),
            Row("MCV", "81", "fL", "80 - 100"),
            Row("MCH", "26.8", "pg", "27 - 32", "L"),
            Row("MCHC", "32.4", "g/dL", "32 - 36"),
            Row("RDW", "15.2", "%", "11.5 - 14.5", "H"),
            Row("Total Leucocyte Count", "6900", "/cumm", "4000 - 11000"),
            Row("Platelet Count", "2,88,000", "/cumm", "1,50,000 - 4,50,000"),
        ]),
        Section("BIOCHEMISTRY & IMMUNOASSAY", [
            Row("Serum Ferritin", "34", "ng/mL", "15 - 150"),
            Row("Serum Iron", "78", "ug/dL", "50 - 170"),
            Row("Vitamin B12", "412", "pg/mL", "200 - 900"),
            Row("Vitamin D (25-OH)", "31", "ng/mL", "30 - 100"),
            Row("TSH", "2.4", "uIU/mL", "0.4 - 4.2"),
        ]),
    ], ["Haemoglobin and iron stores improving on treatment."]),
    # --- Harjeet Singh, 61: chronic kidney disease slowly progressing, new diabetes.
    Report("06_harjeet-singh_2026-02-18_citycare.pdf", CITYCARE, HARJEET, "18/02/2026 10:20", "18/02/2026 16:05", [
        kft("1.6", "H", "48", "H", "7.9", "H", "139", "5.2", "H", "8.9", "46", "L"),
        lipids("196", "", "162", "H", "39", "L", "124", "H", "32"),
        thyroid("6.8", "H", "0.9", "2.6"),
        Section("HAEMATOLOGY", [
            Row("Haemoglobin", "12.1", "g/dL", "13.0 - 17.0", "L"),
            Row("Total Leucocyte Count", "8100", "/cumm", "4000 - 11000"),
            Row("Platelet Count", "2,02,000", "/cumm", "1,50,000 - 4,50,000"),
        ]),
    ], ["Known case of hypertension. eGFR calculated by CKD-EPI 2021 equation."]),
    Report("07_harjeet-singh_2026-07-30_citycare.pdf", CITYCARE, HARJEET, "30/07/2026 09:40", "30/07/2026 15:50", [
        kft("1.8", "H", "54", "H", "8.2", "H", "138", "5.4", "H", "8.7", "41", "L"),
        sugar("132", "H", "204", "H", "7.2", "H"),
        lipids("182", "", "150", "H", "41", "", "112", "H", "30"),
        Section("HAEMATOLOGY", [
            Row("Haemoglobin", "11.4", "g/dL", "13.0 - 17.0", "L"),
            Row("Total Leucocyte Count", "7600", "/cumm", "4000 - 11000"),
            Row("Platelet Count", "1,96,000", "/cumm", "1,50,000 - 4,50,000"),
        ]),
    ], ["Renal parameters worsened since February. HbA1c in the diabetic range - new finding.",
        "Advised: nephrology review, avoid NSAIDs, potassium-restricted diet as per dietitian."]),
    # --- Aarav Mehta, 27: dengue panel - two-column layout, qualitative rows.
    Report("09_aarav-mehta_2026-09-02_punjab-diagnostic_dengue.pdf", PUNJAB, AARAV, "02/09/2026 11:10", "02/09/2026 13:35", [
        Section("HAEMATOLOGY", [
            Row("Haemoglobin", "15.1", "g/dL", "13.0 - 17.0"),
            Row("Total Leucocyte Count", "3200", "/cumm", "4000 - 11000", "L"),
            Row("Platelet Count", "82,000", "/cumm", "1,50,000 - 4,50,000", "L"),
            Row("PCV", "46", "%", "40 - 50"),
            Row("Neutrophils", "48", "%", "40 - 75"),
            Row("Lymphocytes", "44", "%", "20 - 45"),
        ]),
        Section("SEROLOGY - DENGUE PANEL", [
            Row("Dengue NS1 Antigen", "POSITIVE", "", ""),
            Row("Dengue IgM Antibody", "Negative", "", ""),
            Row("Dengue IgG Antibody", "Negative", "", ""),
        ]),
        Section("BIOCHEMISTRY", [
            Row("SGOT (AST)", "88", "U/L", "0 - 40", "H"),
            Row("SGPT (ALT)", "72", "U/L", "0 - 41", "H"),
        ]),
    ], ["Thrombocytopenia with NS1 positive - repeat platelet count daily as advised by the physician."],
        two_column=True),
]

SCAN_OF = "03_ramesh-kumar_2026-09-10_punjab-diagnostic.pdf"
SCAN_FILE = "08_ramesh-kumar_2026-09-10_phone-photo.jpg"


# --------------------------------------------------------------- drawing
W, H = 595, 842   # A4 points
LEFT, RIGHT = 42, W - 42


def text(page, x, y, s, size=9, bold=False, colour=(0, 0, 0)):
    page.insert_text((x, y), s, fontsize=size, fontname="hebo" if bold else "helv", color=colour)


def header(page, lab: Lab, patient: Patient, collected: str, reported: str, page_no: int, pages: int):
    y = 46
    page.draw_rect(pymupdf.Rect(0, 0, W, 6), color=lab.colour, fill=lab.colour)
    text(page, LEFT, y, lab.name, 15, True, lab.colour)
    text(page, LEFT, y + 14, lab.line2, 8)
    text(page, LEFT, y + 25, lab.line3, 8)
    page.draw_line((LEFT, y + 34), (RIGHT, y + 34), color=lab.colour, width=1.2)
    y += 52
    # patient block: two columns, the identifiers the masking step is for
    page.draw_rect(pymupdf.Rect(LEFT, y - 12, RIGHT, y + 44), color=(0.75, 0.75, 0.75), width=0.6)
    lx, rx = LEFT + 8, W / 2 + 10
    text(page, lx, y, "Name", 8.5, True); text(page, lx + 62, y, f": {patient.name}", 8.5)
    text(page, rx, y, "UHID / Reg. No.", 8.5, True); text(page, rx + 78, y, f": {patient.uhid}", 8.5)
    text(page, lx, y + 13, "Age / Sex", 8.5, True); text(page, lx + 62, y + 13, f": {patient.age_sex}", 8.5)
    text(page, rx, y + 13, "Collected on", 8.5, True); text(page, rx + 78, y + 13, f": {collected}", 8.5)
    text(page, lx, y + 26, "Ref. By", 8.5, True); text(page, lx + 62, y + 26, f": {patient.ref_by}", 8.5)
    text(page, rx, y + 26, "Reported on", 8.5, True); text(page, rx + 78, y + 26, f": {reported}", 8.5)
    text(page, lx, y + 39, "Mobile", 8.5, True); text(page, lx + 62, y + 39, f": {patient.mobile}", 8.5)
    text(page, rx, y + 39, "Address", 8.5, True); text(page, rx + 78, y + 39, f": {patient.address[:40]}", 8.5)
    return y + 66


def footer(page, lab: Lab):
    y = H - 60
    page.draw_line((LEFT, y), (RIGHT, y), color=(0.7, 0.7, 0.7), width=0.5)
    text(page, LEFT, y + 14, "Dr. Meenakshi Rao, MD (Pathology) - Consultant Pathologist", 8, True)
    text(page, LEFT, y + 25, "This report is for the physician's interpretation. Values marked H / L lie outside the printed reference range.", 7.5)
    text(page, LEFT, y + 35, "*** End of report ***  Not valid for medico-legal purposes.", 7.5)


def table_header(page, y, lab: Lab, cols):
    page.draw_rect(pymupdf.Rect(LEFT, y - 10, RIGHT, y + 4), color=(0.92, 0.92, 0.92), fill=(0.92, 0.92, 0.92), width=0)
    for label, x in cols:
        text(page, x, y, label, 8, True)
    return y + 14


def draw_report(r: Report) -> bytes:
    doc = pymupdf.open()
    # page budget: ~27 rows per page on a table layout
    rows_per_page = 30 if not r.two_column else 40
    total_rows = sum(len(s.rows) + 2 for s in r.sections) + len(r.notes) + 2
    pages = max(1, -(-total_rows // rows_per_page))
    page = doc.new_page(width=W, height=H)
    page_no = 1
    y = header(page, r.lab, r.patient, r.collected, r.reported, page_no, pages)
    if r.two_column:
        cols = [("Investigation", LEFT), ("Result", LEFT + 150), ("Unit", LEFT + 200), ("Ref. range", LEFT + 250)]
    else:
        cols = [("Investigation", LEFT), ("Result", LEFT + 250), ("Unit", LEFT + 320), ("Biological ref. range", LEFT + 400)]
    lines_on_page = 0
    for section in r.sections:
        if y > H - 120:
            footer(page, r.lab)
            page = doc.new_page(width=W, height=H)
            page_no += 1
            y = header(page, r.lab, r.patient, r.collected, r.reported, page_no, pages)
        text(page, LEFT, y, section.title, 9.5, True, r.lab.colour)
        y += 12
        y = table_header(page, y, r.lab, cols)
        for row in section.rows:
            if y > H - 80:
                footer(page, r.lab)
                page = doc.new_page(width=W, height=H)
                page_no += 1
                y = header(page, r.lab, r.patient, r.collected, r.reported, page_no, pages)
                y = table_header(page, y, r.lab, cols)
            name_x, val_x, unit_x, ref_x = (c[1] for c in cols)
            text(page, name_x, y, row.name, 8.5)
            value = row.value + (f" {row.flag}" if row.flag else "")
            text(page, val_x, y, value, 8.5, bool(row.flag), (0.7, 0.1, 0.1) if row.flag else (0, 0, 0))
            if row.unit:
                text(page, unit_x, y, row.unit, 8.5)
            if row.ref:
                text(page, ref_x, y, row.ref, 8.5)
            y += 12.5
            lines_on_page += 1
        y += 8
    if r.notes:
        if y > H - 130:  # remarks never run into the footer
            footer(page, r.lab)
            page = doc.new_page(width=W, height=H)
            page_no += 1
            y = header(page, r.lab, r.patient, r.collected, r.reported, page_no, pages)
        y += 4
        text(page, LEFT, y, "Remarks", 9, True)
        y += 12
        for n in r.notes:
            text(page, LEFT, y, n, 8)
            y += 11
    footer(page, r.lab)
    # the page count is only known now: label every page
    for i, pg in enumerate(doc, start=1):
        text(pg, RIGHT - 60, 30, f"Page {i} of {len(doc)}", 7.5)
    data = doc.tobytes()
    doc.close()
    return data


def phone_photo(pdf_bytes: bytes) -> bytes:
    """Page 1 rendered like a phone photo: slight tilt, warm cast, JPEG."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pix = doc[0].get_pixmap(dpi=170)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    doc.close()
    im = im.rotate(-1.2, resample=Image.BICUBIC, expand=True, fillcolor=(210, 205, 195))
    # warm, slightly dim paper as a phone camera sees it
    r, g, b = im.split()
    r = r.point(lambda v: min(255, int(v * 0.97)))
    g = g.point(lambda v: int(v * 0.95))
    b = b.point(lambda v: int(v * 0.88))
    im = Image.merge("RGB", (r, g, b))
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=78)
    return out.getvalue()


def write_all() -> None:
    os.makedirs(OUT, exist_ok=True)
    pdfs = {}
    for r in REPORTS:
        data = draw_report(r)
        pdfs[r.file] = data
        with open(os.path.join(OUT, r.file), "wb") as f:
            f.write(data)
        print("wrote", r.file, f"{len(data) // 1024} KB")
    photo = phone_photo(pdfs[SCAN_OF])
    with open(os.path.join(OUT, SCAN_FILE), "wb") as f:
        f.write(photo)
    print("wrote", SCAN_FILE, f"{len(photo) // 1024} KB")


def check() -> int:
    """Parse every PDF exactly as the app does (pdfplumber + app/digital.py)
    and report rows found vs rows drawn, plus how many map to LOINC codes."""
    sys.path.insert(0, BACKEND)
    import pdfplumber
    from app import digital, loinc
    bad = 0
    for r in REPORTS:
        drawn = [row for s in r.sections for row in s.rows if row.unit or row.ref]
        found = []
        with pdfplumber.open(os.path.join(OUT, r.file)) as pdf:
            for i, page in enumerate(pdf.pages):
                doc = digital.parse_page(page, i)
                found += [it for it in doc["items"] if it["kind"] == "lab_test"]
        mapped = sum(1 for it in found if loinc.code_for(it["name"], it.get("unit")))
        names = {it["name"].strip().lower() for it in found}
        missing = [row.name for row in drawn if row.name.strip().lower() not in names]
        ok = not missing and len(found) == len(drawn)
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {r.file}: {len(found)}/{len(drawn)} rows, {mapped} mapped to LOINC"
              + (f"; missing {missing}" if missing else ""))
    return bad


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(1 if check() else 0)
    write_all()
