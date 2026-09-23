"""Test-name normalization: printed lab names -> LOINC codes.

"S. Creatinine", "Creatinine, Serum" and "CREAT" are the same test from
three labs; the longitudinal record (trends, the doctor summary) only works
once they share one code. PROJECT_OVERVIEW section 6 risk 8: start with the
~50 tests Indian reports carry most (CBC, sugar, lipids, kidney, liver,
thyroid, electrolytes, vitamins/iron) and leave the rest unmapped for
review - an unmapped name is shown as "not grouped yet", never guessed.

Every code below was checked on 2026-09-18 against the NLM Clinical Tables
LOINC service (clinicaltables.nlm.nih.gov, loinc_items) - code and long
common name - not typed from memory.

Matching is token based on the normalized name: every `need` group must be
present (any one alternative per group), no `avoid` token may be. The
catalogue is ordered specific-first (HbA1c before haemoglobin, HDL/LDL
before total cholesterol, fasting glucose before plain glucose).
"""

import re
from dataclasses import dataclass, field

VERSION = "loinc-map-v1"


@dataclass(frozen=True)
class Test:
    code: str
    name: str                 # display name (English - how reports print it)
    category: str             # blood_count | sugar | lipids | kidney | liver | thyroid | electrolytes | vitamins
    unit: str                 # canonical display unit of the series
    need: tuple[frozenset[str], ...]
    avoid: frozenset[str] = frozenset()
    # accepted units (normalized) -> factor to the canonical unit
    units: dict[str, float] = field(default_factory=dict)


def _t(code, name, category, unit, need, avoid=(), units=None) -> Test:
    return Test(code, name, category, unit,
                tuple(frozenset(g.split("|")) for g in need),
                frozenset(avoid), units or {})


# unit tables (normalized unit strings, see norm_unit). Molar conversions
# are molar-mass derived: glucose 180.16 g/mol (x18.016), cholesterol 386.65
# (x38.67), triglyceride as triolein 885.7 (x88.57), creatinine 113.12
# (umol/L / 88.4), urea 60.06 (x6.006), urea nitrogen 2 x 14.007 (x2.801),
# urate 168.11 (umol/L / 59.48), bilirubin 584.66 (umol/L / 17.1), calcium
# 40.08 (x4.008).
MGDL = {"mg/dl": 1.0}
GDL = {"g/dl": 1.0, "g/l": 0.1}
PCT = {"%": 1.0}
UL = {"u/l": 1.0}
MMOL = {"mmol/l": 1.0}
PER_UL = {"/ul": 1.0, "10^3/ul": 1000.0, "thou/ul": 1000.0, "k/ul": 1000.0,
          "10^9/l": 1000.0}
PLATELETS = {**PER_UL, "lakh/ul": 100000.0, "lakhs/ul": 100000.0}
MILLION_UL = {"million/ul": 1.0, "10^6/ul": 1.0, "10^12/l": 1.0}


def _mol(factor: float) -> dict[str, float]:
    return {"mg/dl": 1.0, "mmol/l": factor}


CATALOGUE: tuple[Test, ...] = (
    # -- sugar ---------------------------------------------------------------
    _t("4548-4", "HbA1c", "sugar", "%", ["hba1c|a1c|glycated|glycosylated"], units=PCT),
    _t("1558-6", "Fasting glucose", "sugar", "mg/dL",
       ["glucose|sugar|fbs", "fasting|f|fbs"], ["urine", "tolerance", "gtt"], _mol(18.016)),
    _t("1521-4", "Glucose, 2 hours after a meal", "sugar", "mg/dL",
       ["glucose|sugar|ppbs", "pp|ppbs|postprandial|post"], ["urine", "tolerance", "gtt"], _mol(18.016)),
    _t("2345-7", "Glucose", "sugar", "mg/dL",
       ["glucose|sugar|rbs"], ["urine", "tolerance", "gtt", "fasting", "pp", "post", "postprandial"],
       _mol(18.016)),
    # -- lipids --------------------------------------------------------------
    _t("2085-9", "HDL cholesterol", "lipids", "mg/dL", ["hdl"], ["ratio", "non", "ldl"], _mol(38.67)),
    _t("13458-5", "VLDL cholesterol", "lipids", "mg/dL", ["vldl"], ["ratio"], _mol(38.67)),
    _t("2089-1", "LDL cholesterol (direct)", "lipids", "mg/dL", ["ldl", "direct"], ["ratio", "hdl"], _mol(38.67)),
    _t("13457-7", "LDL cholesterol", "lipids", "mg/dL", ["ldl"], ["ratio", "hdl", "vldl", "direct"], _mol(38.67)),
    _t("2571-8", "Triglycerides", "lipids", "mg/dL", ["triglyceride|triglycerides|tg"], ["ratio"], _mol(88.57)),
    _t("2093-3", "Total cholesterol", "lipids", "mg/dL", ["cholesterol|chol"],
       ["hdl", "ldl", "vldl", "non", "ratio"], _mol(38.67)),
    # -- blood count ---------------------------------------------------------
    _t("786-4", "MCHC", "blood_count", "g/dL", ["mchc"], units=GDL),
    _t("785-6", "MCH", "blood_count", "pg", ["mch"], units={"pg": 1.0}),
    _t("787-2", "MCV", "blood_count", "fL", ["mcv"], units={"fl": 1.0}),
    _t("788-0", "RDW", "blood_count", "%", ["rdw"], units=PCT),
    _t("718-7", "Haemoglobin", "blood_count", "g/dL", ["hemoglobin"],
       ["a1c", "glycated", "glycosylated", "mean", "corpuscular", "urine", "plasma"], GDL),
    _t("4544-3", "Haematocrit (PCV)", "blood_count", "%", ["hematocrit|pcv|hct"], units=PCT),
    _t("789-8", "RBC count", "blood_count", "million/µL", ["rbc|erythrocyte|erythrocytes"],
       ["distribution", "sedimentation", "urine", "nucleated"], MILLION_UL),
    _t("6690-2", "WBC count", "blood_count", "/µL", ["wbc|tlc|leucocyte|leukocyte|leucocytes|leukocytes"],
       ["urine", "differential", "dlc"], PER_UL),
    _t("777-3", "Platelet count", "blood_count", "/µL", ["platelet|platelets|plt"], ["mean", "urine"], PLATELETS),
    _t("770-8", "Neutrophils", "blood_count", "%", ["neutrophil|neutrophils|polymorphs"], ["absolute"], PCT),
    _t("736-9", "Lymphocytes", "blood_count", "%", ["lymphocyte|lymphocytes"], ["absolute"], PCT),
    _t("5905-5", "Monocytes", "blood_count", "%", ["monocyte|monocytes"], ["absolute"], PCT),
    _t("713-8", "Eosinophils", "blood_count", "%", ["eosinophil|eosinophils"], ["absolute"], PCT),
    _t("706-2", "Basophils", "blood_count", "%", ["basophil|basophils"], ["absolute"], PCT),
    _t("4537-7", "ESR", "blood_count", "mm/h", ["esr|sedimentation"], units={"mm/h": 1.0}),
    # -- kidney --------------------------------------------------------------
    _t("2160-0", "Creatinine", "kidney", "mg/dL", ["creatinine"],
       ["urine", "clearance", "ratio", "kinase"], {"mg/dl": 1.0, "umol/l": 1 / 88.4}),
    _t("3094-0", "Urea nitrogen (BUN)", "kidney", "mg/dL", ["bun|nitrogen"], ["ratio", "urine"], _mol(2.801)),
    _t("3091-6", "Urea", "kidney", "mg/dL", ["urea"], ["nitrogen", "ratio", "urine"], _mol(6.006)),
    _t("3084-1", "Uric acid", "kidney", "mg/dL", ["uric|urate"], ["urine"],
       {"mg/dl": 1.0, "umol/l": 1 / 59.48}),
    # -- liver ---------------------------------------------------------------
    _t("1968-7", "Bilirubin, direct", "liver", "mg/dL", ["bilirubin", "direct|conjugated"],
       ["urine", "indirect", "unconjugated"], {"mg/dl": 1.0, "umol/l": 1 / 17.1}),
    _t("1971-1", "Bilirubin, indirect", "liver", "mg/dL", ["bilirubin", "indirect|unconjugated"],
       ["urine"], {"mg/dl": 1.0, "umol/l": 1 / 17.1}),
    _t("1975-2", "Bilirubin, total", "liver", "mg/dL", ["bilirubin"], ["urine", "direct", "conjugated"],
       {"mg/dl": 1.0, "umol/l": 1 / 17.1}),
    _t("1742-6", "ALT (SGPT)", "liver", "U/L", ["alt|sgpt|alanine"], ["ratio"], UL),
    _t("1920-8", "AST (SGOT)", "liver", "U/L", ["ast|sgot|aspartate"], ["ratio"], UL),
    _t("6768-6", "Alkaline phosphatase", "liver", "U/L", ["alp|alkaline"], units=UL),
    _t("2324-2", "GGT", "liver", "U/L", ["ggt|ggtp|gamma"], units=UL),
    _t("10834-0", "Globulin", "liver", "g/dL", ["globulin"], ["ratio", "binding", "immuno", "immunoglobulin"], GDL),
    _t("1751-7", "Albumin", "liver", "g/dL", ["albumin"], ["ratio", "micro", "microalbumin", "urine", "globulin"], GDL),
    _t("2885-2", "Total protein", "liver", "g/dL", ["protein|proteins", "total"], ["urine", "reactive", "ratio"], GDL),
    # -- thyroid -------------------------------------------------------------
    _t("3016-3", "TSH", "thyroid", "µIU/mL", ["tsh|thyrotropin|stimulating"], units={"uiu/ml": 1.0}),
    _t("3024-7", "Free T4", "thyroid", "ng/dL", ["ft4|t4 free|free t4"], units={"ng/dl": 1.0}),
    _t("3051-0", "Free T3", "thyroid", "pg/mL", ["ft3|t3 free|free t3"], units={"pg/ml": 1.0}),
    _t("3026-2", "T4, total", "thyroid", "µg/dL", ["t4|thyroxine"], ["free", "ft4"], {"ug/dl": 1.0}),
    _t("3053-6", "T3, total", "thyroid", "ng/dL", ["t3|triiodothyronine"], ["free", "ft3", "reverse"],
       {"ng/dl": 1.0}),
    # -- electrolytes & minerals ----------------------------------------------
    _t("2951-2", "Sodium", "electrolytes", "mmol/L", ["sodium|na"], ["urine"], MMOL),
    _t("2823-3", "Potassium", "electrolytes", "mmol/L", ["potassium|k"], ["urine", "vitamin", "vit"], MMOL),
    _t("2075-0", "Chloride", "electrolytes", "mmol/L", ["chloride|cl"], ["urine"], MMOL),
    _t("17861-6", "Calcium", "electrolytes", "mg/dL", ["calcium|ca"],
       ["urine", "ionized", "ionised", "125", "199", "153", "antigen"],
       {"mg/dl": 1.0, "mmol/l": 4.008}),
    # -- vitamins & iron -------------------------------------------------------
    _t("62292-8", "Vitamin D (25-OH)", "vitamins", "ng/mL", ["vitamin|vit", "d|d3|oh"], ["b12"],
       {"ng/ml": 1.0, "nmol/l": 1 / 2.496}),
    _t("2132-9", "Vitamin B12", "vitamins", "pg/mL", ["b12|cobalamin|cyanocobalamin"],
       units={"pg/ml": 1.0}),
    _t("2276-4", "Ferritin", "vitamins", "ng/mL", ["ferritin"], units={"ng/ml": 1.0, "ug/l": 1.0}),
    _t("2502-3", "Iron saturation", "vitamins", "%", ["saturation"], units=PCT),
    _t("2500-7", "Iron binding capacity (TIBC)", "vitamins", "µg/dL", ["tibc|binding"],
       ["uibc", "unsaturated"], {"ug/dl": 1.0}),
    _t("2498-4", "Iron", "vitamins", "µg/dL", ["iron"], ["binding", "saturation", "tibc", "uibc", "unsaturated"],
       {"ug/dl": 1.0}),
)

BY_CODE = {t.code: t for t in CATALOGUE}

# spelling variants and abbreviations folded before matching
_SYNONYMS = {
    "haemoglobin": "hemoglobin", "hb": "hemoglobin", "hgb": "hemoglobin",
    "haematocrit": "hematocrit", "leukocyte": "leucocyte", "creat": "creatinine",
    "polymorph": "polymorphs", "sr": "", "s": "", "serum": "", "plasma": "",
    "blood": "", "level": "", "levels": "", "count": "", "test": "",
    "tot": "total", "cholestrol": "cholesterol",
}


def norm_name(name: str) -> str:
    """'S. Creatinine' -> 'creatinine', 'R.B.C Count' -> 'rbc'."""
    n = name.lower().replace(".", "")
    n = re.sub(r"hb\s*a1c", "hba1c", n)
    n = re.sub(r"[^a-z0-9]+", " ", n)
    n = re.sub(r"post\s+prandial", "postprandial", n)
    words = [_SYNONYMS.get(w, w) for w in n.split()]
    return " ".join(w for w in words if w)


def code_for(name: str | None, unit: str | None = None) -> str | None:
    """LOINC code for a printed test name, or None when not (yet) mapped.
    Differential counts (%) only map when the unit is a percentage - the
    same names printed per µL are absolute counts, a different test."""
    if not name:
        return None
    text = norm_name(name)
    if not text:
        return None
    words = set(text.split())
    for test in CATALOGUE:
        if test.avoid & words:
            continue
        if all(any((alt in words) if " " not in alt else (alt in text) for alt in group)
               for group in test.need):
            if test.unit == "%" and test.category == "blood_count" and test.code != "4544-3" \
                    and test.code != "788-0" and unit and norm_unit(unit) != "%":
                return None
            return test.code
    return None


_UNIT_FOLD = [
    (r"[µμ]", "u"), (r"\s+", ""), (r"cumm|cu\.?mm|mm3|mm\^3", "ul"),
    (r"microlitre|microliter", "ul"), (r"gms?/", "g/"), (r"gm%|g%", "g/dl"),
    (r"mg%", "mg/dl"), (r"meq/l", "mmol/l"), (r"miu/l", "uiu/ml"), (r"(?<![mu])iu/l", "u/l"),
    (r"mcg", "ug"), (r"mm/hr|mm/1sthr|mm/1st hr|mm/h(our)?", "mm/h"),
    (r"³", "^3"), (r"⁶", "^6"), (r"⁹", "^9"), (r"¹²", "^12"),
    (r"x10|\*10|×10", "10"), (r"10\^?3", "10^3"), (r"10\^?6", "10^6"),
    (r"cells/", "/"), (r"^fl$", "fl"), (r"millions?/", "million/"), (r"mill/", "million/"),
    (r"lacs?/|lakhs?/", "lakh/"), (r"thousands?/", "thou/"),
]


def norm_unit(unit: str | None) -> str:
    u = (unit or "").lower()
    for pattern, repl in _UNIT_FOLD:
        u = re.sub(pattern, repl, u)
    return u


def to_canonical(code: str, value: float, unit: str | None) -> float | None:
    """The value in the series' canonical unit, or None when the printed
    unit is not one this test is known to come in (kept out of the chart
    rather than plotted on a wrong scale). A missing unit is read as the
    canonical one - what Indian labs print for every test here."""
    test = BY_CODE[code]
    u = norm_unit(unit)
    if not u:
        return value
    factor = test.units.get(u)
    return None if factor is None else value * factor
