"""WHO 2019 CVD risk models (South Asia recalibration) - 10-year risk of
fatal + non-fatal myocardial infarction and stroke.

WHO CVD Risk Chart Working Group. World Health Organization cardiovascular
disease risk charts: revised models to estimate risk in 21 global regions.
Lancet Glob Health. 2019;7(10):e1332-e1345.
doi:10.1016/S2214-109X(19)30318-3 (Kaptoge et al.)

Ported from the MIT-licensed WHORiskCalculator 1.0.0 CRAN package (Pedot,
2026), which carries the published model coefficients and the GBD
region-specific incidence rates used for recalibration. Only the
south_asia region is transcribed here - Sehat Sathi's audience; the
transcription is verified verbatim against the R source by the unit tests.

Two models, as published:
- lab model:     age, sex, SBP, total cholesterol (mmol/L), smoking, diabetes
- non-lab model: age, sex, SBP, BMI, smoking (for when no lipid panel exists)

Both return a probability 0-1. The API NEVER surfaces the probability -
it is banded into the three precaution bands upstream (PLAN.md section 7);
the raw value is stored only in the append-only risk_assessments audit row.
Valid age range is 40-80 (the published charts' range) - callers must not
compute outside it.
"""

MODEL_ID_LAB = "who-cvd-2019-lab"
MODEL_ID_NONLAB = "who-cvd-2019-nonlab"
MODEL_VERSION = "2019/south_asia"

AGE_MIN, AGE_MAX = 40, 80

# GBD incidence per 100,000 person-years, south_asia, 5-year bands 40-44..75-79
_INCIDENCE = {
    "mi": {
        "male":   (111, 172, 258, 375, 529, 727, 972, 1265),
        "female": (43, 68, 106, 160, 235, 336, 469, 639),
    },
    "stroke": {
        "male":   (70, 111, 170, 253, 367, 518, 712, 955),
        "female": (52, 84, 131, 199, 293, 422, 592, 811),
    },
}

# Cox log hazard ratios; variables centered at age 60, SBP 120 mmHg,
# cholesterol 6 mmol/L, BMI 25 kg/m2. Keys: main effects + age interactions.
_LAB_COEF = {
    "mi": {
        "male": dict(age=0.0719227, chol=0.2284944, sbp=0.0132183,
                     diabetes=0.6410114, smoking=0.5638109,
                     chol_age=-0.0045806, sbp_age=-0.0001576,
                     diabetes_age=-0.0124966, smoking_age=-0.0182545),
        "female": dict(age=0.1020713, chol=0.2050377, sbp=0.015823,
                       diabetes=1.070358, smoking=1.053223,
                       chol_age=-0.0051932, sbp_age=-0.0001378,
                       diabetes_age=-0.0234174, smoking_age=-0.0332666),
    },
    "stroke": {
        "male": dict(age=0.0986578, chol=0.029526, sbp=0.0222629,
                     diabetes=0.6268712, smoking=0.4981217,
                     chol_age=0.00142, sbp_age=-0.0004147,
                     diabetes_age=-0.026302, smoking_age=-0.0150561),
        "female": dict(age=0.1056632, chol=0.0257782, sbp=0.0206278,
                       diabetes=0.8581998, smoking=0.7443627,
                       chol_age=-0.0021387, sbp_age=-0.0004897,
                       diabetes_age=-0.0209826, smoking_age=-0.0200822),
    },
}

_NONLAB_COEF = {
    "mi": {
        "male": dict(age=0.073593, bmi=0.0337219, sbp=0.0133937,
                     smoking=0.5954767, bmi_age=-0.0010432,
                     sbp_age=-0.0001837, smoking_age=-0.0200831),
        "female": dict(age=0.1049418, bmi=0.0257616, sbp=0.016726,
                       smoking=1.093132, bmi_age=-0.0006537,
                       sbp_age=-0.0001966, smoking_age=-0.0343739),
    },
    "stroke": {
        "male": dict(age=0.097674, bmi=0.0159518, sbp=0.0227294,
                     smoking=0.4999862, bmi_age=-0.0003516,
                     sbp_age=-0.0004374, smoking_age=-0.0153895),
        "female": dict(age=0.1046105, bmi=0.0036406, sbp=0.0216741,
                       smoking=0.7399405, bmi_age=-0.0000129,
                       sbp_age=-0.0005311, smoking_age=-0.0203997),
    },
}

MG_DL_PER_MMOL_CHOL = 38.67  # total cholesterol mg/dL -> mmol/L divisor


def _baseline_survival(outcome: str, sex: str, age: float) -> float:
    """10-year outcome-free survival at baseline risk-factor levels,
    recalibrated to south_asia GBD incidence for the caller's age band
    (the simplified recalibration the R package uses)."""
    idx = max(0, min(7, int((age - 40) // 5)))
    annual = _INCIDENCE[outcome][sex][idx] / 100_000
    import math
    return math.exp(-10 * annual)


def _risk(coef: dict, s0: float, terms: dict[str, float]) -> float:
    import math
    lp = sum(coef[k] * v for k, v in terms.items())
    return min(1.0, max(0.0, 1 - s0 ** math.exp(lp)))


def risk_lab(*, age: float, sex: str, sbp: float, total_chol_mmol: float,
             smoking: bool, diabetes: bool) -> float:
    """Laboratory-based 10-year CVD risk, 0-1."""
    a, s, c = age - 60, sbp - 120, total_chol_mmol - 6
    smk, dia = float(smoking), float(diabetes)
    p = 1.0
    for outcome in ("mi", "stroke"):
        coef = _LAB_COEF[outcome][sex]
        terms = {"age": a, "chol": c, "sbp": s, "diabetes": dia,
                 "smoking": smk, "chol_age": c * a, "sbp_age": s * a,
                 "diabetes_age": dia * a, "smoking_age": smk * a}
        p *= 1 - _risk(coef, _baseline_survival(outcome, sex, age), terms)
    return 1 - p


def risk_nonlab(*, age: float, sex: str, sbp: float, bmi: float,
                smoking: bool) -> float:
    """Non-laboratory 10-year CVD risk, 0-1. Underestimates in diabetics
    (diabetes is not a predictor here) - callers prefer the lab model
    whenever a cholesterol value exists."""
    a, s, b = age - 60, sbp - 120, bmi - 25
    smk = float(smoking)
    p = 1.0
    for outcome in ("mi", "stroke"):
        coef = _NONLAB_COEF[outcome][sex]
        terms = {"age": a, "bmi": b, "sbp": s, "smoking": smk,
                 "bmi_age": b * a, "sbp_age": s * a, "smoking_age": smk * a}
        p *= 1 - _risk(coef, _baseline_survival(outcome, sex, age), terms)
    return 1 - p
