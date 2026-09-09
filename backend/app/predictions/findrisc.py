"""FINDRISC - the Finnish Diabetes Risk Score, as published.

Lindström J, Tuomilehto J. The Diabetes Risk Score: a practical tool to
predict type 2 diabetes risk. Diabetes Care. 2003;26(3):725-731.
doi:10.2337/diacare.26.3.725

Eight questionnaire items, 0-26 points. Pure function; the published
point values and band cut-offs are transcribed verbatim so the unit tests
can check them against the paper's scoring sheet. FINDRISC estimates the
10-year risk of developing type 2 diabetes in people NOT already
diagnosed - callers must skip it for diagnosed diabetics.
"""

from dataclasses import dataclass

MODEL_ID = "findrisc"
MODEL_VERSION = "2003"

# published band labels by total score (0-26)
BANDS = (
    (7, "low"),                 # < 7
    (12, "slightly_elevated"),  # 7-11
    (15, "moderate"),           # 12-14
    (21, "high"),               # 15-20
    (27, "very_high"),          # >= 21
)


@dataclass(frozen=True)
class FindriscResult:
    score: int          # 0-26
    band: str           # low | slightly_elevated | moderate | high | very_high
    points: dict        # per-item points, the "what drives this" breakdown


def age_points(age: int) -> int:
    if age < 45:
        return 0
    if age < 55:
        return 2
    if age < 65:
        return 3
    return 4


def bmi_points(bmi: float) -> int:
    if bmi < 25:
        return 0
    if bmi <= 30:
        return 1
    return 3


def waist_points(waist_cm: float, sex: str) -> int:
    if sex == "male":
        if waist_cm < 94:
            return 0
        return 3 if waist_cm <= 102 else 4
    if waist_cm < 80:
        return 0
    return 3 if waist_cm <= 88 else 4


def score(*, age: int, bmi: float, waist_cm: float, sex: str,
          physical_activity: bool, vegetables_daily: bool,
          bp_medication: bool, high_glucose_history: bool,
          family_diabetes: str) -> FindriscResult:
    """family_diabetes: none | second_degree | first_degree."""
    points = {
        "age": age_points(age),
        "bmi": bmi_points(bmi),
        "waist": waist_points(waist_cm, sex),
        "physical_activity": 0 if physical_activity else 2,
        "vegetables": 0 if vegetables_daily else 1,
        "bp_medication": 2 if bp_medication else 0,
        "high_glucose_history": 5 if high_glucose_history else 0,
        "family_diabetes": {"none": 0, "second_degree": 3,
                            "first_degree": 5}[family_diabetes],
    }
    total = sum(points.values())
    band = next(label for limit, label in BANDS if total < limit)
    return FindriscResult(score=total, band=band, points=points)
