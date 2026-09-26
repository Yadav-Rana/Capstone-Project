"""Values that cannot be real: misreads and unit slips caught before they
are trusted.

A reader (AI or text layer) can drop a decimal point ("14.0" -> "140"),
put a value on the wrong line, or pair a number with the wrong unit (a
haemoglobin of 140 is right in g/L and impossible in g/dL). Once the user
confirms such a value it would flow into the trend charts, the precaution
cards and the doctor summary. So every value is checked against limits
that no living person's result falls outside, and the user is asked to
look again before it is trusted.

The limits are deliberately WIDE - far outside any reference range, wider
than the extremes seen in intensive care. They are there to catch values
that are wrong, never to judge values that are merely very high or low;
that is what the printed range (and the doctor) is for. A value outside
them is "impossible"; a printed range whose low end is above its high end
is "range_reversed" (a misread range makes every high/low flag wrong).

Report values can still be kept as printed after a warning (a lab can
misprint; the page is the record), but kept impossible values stay out of
trends and predictions. Logged vitals have no paper behind them, so the
API refuses impossible ones outright.
"""

import re
from dataclasses import dataclass

from . import loinc
from .predictions.values import parse_number

VERSION = "plausibility-v1"

# LOINC code -> (lowest, highest) possible value, in the test's canonical
# unit (app/loinc.py CATALOGUE). Checked on the value converted from its
# printed unit, so 140 g/L passes as 14 g/dL while 140 g/dL does not.
LIMITS: dict[str, tuple[float, float]] = {
    # sugar
    "4548-4": (2, 25),            # HbA1c %
    "1558-6": (10, 3000),         # fasting glucose mg/dL
    "1521-4": (10, 3000),         # glucose after a meal mg/dL
    "2345-7": (10, 3000),         # glucose mg/dL
    # lipids, mg/dL
    "2085-9": (2, 250),           # HDL
    "13458-5": (0, 2000),         # VLDL
    "2089-1": (1, 1500),          # LDL direct
    "13457-7": (0, 1500),         # LDL (calculated)
    "2571-8": (5, 15000),         # triglycerides
    "2093-3": (20, 2000),         # total cholesterol
    # blood count
    "786-4": (15, 50),            # MCHC g/dL
    "785-6": (5, 60),             # MCH pg
    "787-2": (30, 200),           # MCV fL
    "788-0": (5, 50),             # RDW %
    "718-7": (1, 25),             # haemoglobin g/dL
    "4544-3": (3, 80),            # haematocrit %
    "789-8": (0.3, 12),           # RBC million/uL
    "6690-2": (50, 1_000_000),    # WBC /uL
    "777-3": (500, 5_000_000),    # platelets /uL
    "770-8": (0, 100),            # neutrophils %
    "736-9": (0, 100),            # lymphocytes %
    "5905-5": (0, 100),           # monocytes %
    "713-8": (0, 100),            # eosinophils %
    "706-2": (0, 100),            # basophils %
    "4537-7": (0, 200),           # ESR mm/h
    # kidney, mg/dL
    "2160-0": (0.05, 40),         # creatinine
    "3094-0": (0.5, 300),         # urea nitrogen
    "3091-6": (1, 650),           # urea
    "3084-1": (0.2, 30),          # uric acid
    # liver
    "1968-7": (0, 50),            # bilirubin direct mg/dL
    "1971-1": (0, 50),            # bilirubin indirect mg/dL
    "1975-2": (0, 80),            # bilirubin total mg/dL
    "1742-6": (0, 30000),         # ALT U/L
    "1920-8": (0, 50000),         # AST U/L
    "6768-6": (1, 10000),         # ALP U/L
    "2324-2": (0, 10000),         # GGT U/L
    "10834-0": (0.3, 12),         # globulin g/dL
    "1751-7": (0.3, 8),           # albumin g/dL
    "2885-2": (1, 20),            # total protein g/dL
    # thyroid
    "3016-3": (0, 1000),          # TSH uIU/mL
    "3024-7": (0, 20),            # free T4 ng/dL
    "3051-0": (0, 50),            # free T3 pg/mL
    "3026-2": (0, 40),            # T4 ug/dL
    "3053-6": (0, 1500),          # T3 ng/dL
    # electrolytes & minerals
    "2951-2": (90, 200),          # sodium mmol/L
    "2823-3": (1, 12),            # potassium mmol/L
    "2075-0": (50, 160),          # chloride mmol/L
    "17861-6": (2, 25),           # calcium mg/dL
    # vitamins & iron
    "62292-8": (0, 400),          # vitamin D ng/mL
    "2132-9": (10, 30000),        # vitamin B12 pg/mL
    "2276-4": (0, 150000),        # ferritin ng/mL
    "2502-3": (0, 100),           # iron saturation %
    "2500-7": (30, 1200),         # TIBC ug/dL
    "2498-4": (1, 1500),          # iron ug/dL
}

# vitals: logged by voice (app/api/vitals.py) or printed on a report
BP_SYSTOLIC = (50, 300)
BP_DIASTOLIC = (20, 200)
BP_MAX_GAP = 200                  # systolic minus diastolic
GLUCOSE_MGDL_PER_MMOL = 18.016
VITAL_LIMITS = {
    "glucose": (10, 3000),        # mg/dL
    "weight": (1, 400),           # kg
    "pulse": (20, 300),           # beats per minute
}
VITAL_UNITS = {"bp": "mmHg", "glucose": "mg/dL", "weight": "kg", "pulse": "bpm"}


@dataclass(frozen=True)
class Check:
    problem: str                  # impossible | range_reversed
    low: float | None = None      # the possible span, in `unit`
    high: float | None = None
    unit: str | None = None

    def as_dict(self) -> dict:
        return {"problem": self.problem, "low": self.low, "high": self.high,
                "unit": self.unit}


def _outside(value: float, span: tuple[float, float]) -> bool:
    return value < span[0] or value > span[1]


# any "a/b" pair: the prediction parser (predictions/values.py) only takes
# well-formed ones, so "13/8" or "80/120" must be caught here, not skipped
_BP_ANY = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*/\s*(\d{1,3}(?:\.\d+)?)")


def _is_bp_name(name: str) -> bool:
    n = name.lower()
    return "pressure" in n or n.replace(".", "").strip() == "bp"


def check_bp(systolic: float, diastolic: float | None) -> Check | None:
    if _outside(systolic, BP_SYSTOLIC):
        return Check("impossible", *BP_SYSTOLIC, "mmHg")
    if diastolic is not None and (
            _outside(diastolic, BP_DIASTOLIC) or diastolic >= systolic
            or systolic - diastolic > BP_MAX_GAP):
        return Check("impossible", None, None, "mmHg")
    return None


def check_vital(kind: str, value: float, value2: float | None = None,
                unit: str | None = None) -> Check | None:
    """A logged vital, before it is saved."""
    if kind == "bp":
        return check_bp(value, value2)
    span = VITAL_LIMITS.get(kind)
    if span is None:
        return None
    if kind == "glucose" and unit and "mmol" in unit.lower():
        value *= GLUCOSE_MGDL_PER_MMOL
    if _outside(value, span):
        return Check("impossible", span[0], span[1], VITAL_UNITS[kind])
    return None


def check_item(name: str | None, value: str | None, unit: str | None,
               ref_low: str | None, ref_high: str | None,
               kind: str = "lab_test") -> Check | None:
    """One report value as it currently reads (extracted, or the user's
    correction). None = nothing wrong that can be told from the text."""
    if not name:
        return None
    if kind == "vital" and _is_bp_name(name):
        m = _BP_ANY.search(value or "")
        if m:
            return check_bp(float(m.group(1)), float(m.group(2)))
    code = loinc.code_for(name, unit)
    span = LIMITS.get(code) if code else None
    if span is not None:
        number = parse_number(value)
        # a unit this test is not known to come in cannot be judged here;
        # trends already keeps such values off the chart
        canonical = (None if number is None
                     else loinc.to_canonical(code, number, unit))
        if canonical is not None and _outside(canonical, span):
            return Check("impossible", span[0], span[1],
                         loinc.BY_CODE[code].unit)
    lo, hi = parse_number(ref_low), parse_number(ref_high)
    if lo is not None and hi is not None and lo > hi:
        return Check("range_reversed")
    return None


def check_value(v) -> Check | None:
    """check_item over anything with name/value/unit/ref_low/ref_high/kind
    (app/review.py ReviewedValue, an ExtractedItem)."""
    return check_item(v.name, v.value, v.unit, v.ref_low, v.ref_high,
                      getattr(v, "kind", "lab_test"))
