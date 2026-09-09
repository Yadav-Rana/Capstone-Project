"""Blood-pressure banding of logged/extracted readings.

Categories follow the 2017 ACC/AHA guideline (Whelton et al., Hypertension
2018;71:e13-e115) - the same cut-offs the WHO HEARTS technical package
uses operationally. Banding only, never a diagnosis: one reading is a
reading, not hypertension.
"""

from dataclasses import dataclass

MODEL_ID = "bp-banding"
MODEL_VERSION = "acc-aha-2017"

CATEGORIES = ("normal", "elevated", "stage_1", "stage_2", "crisis")


@dataclass(frozen=True)
class BpResult:
    category: str   # normal | elevated | stage_1 | stage_2 | crisis
    systolic: float
    diastolic: float | None


def band(systolic: float, diastolic: float | None) -> BpResult:
    """Classify one reading; the higher of the two components wins."""
    dia = diastolic if diastolic is not None else 0
    if systolic >= 180 or dia >= 120:
        cat = "crisis"
    elif systolic >= 140 or dia >= 90:
        cat = "stage_2"
    elif systolic >= 130 or dia >= 80:
        cat = "stage_1"
    elif systolic >= 120:
        cat = "elevated"
    else:
        cat = "normal"
    return BpResult(category=cat, systolic=systolic, diastolic=diastolic)
