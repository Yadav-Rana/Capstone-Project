"""PredictionEngine - tier 1, deterministic (PLAN.md section 7).

Mirrors the extraction-engine pattern: a Protocol, versioned output, a
factory on a settings literal. The engine turns gathered inputs into one
Assessment per tracked condition; every published score is a pure function
in its own module, verified against its paper's scoring sheet by tests.

Output discipline: three precaution bands only (no_action / watch /
discuss). Raw scores and probabilities go into `detail` for the append-only
audit row - the API never surfaces them.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from ..config import get_settings
from . import bp as bp_score
from . import findrisc, trend, who_cvd
from .values import PredictionInputs, SeriesPoint

CONDITIONS = ("blood_sugar", "heart", "blood_pressure")

BANDS = ("no_action", "watch", "discuss")


def worst(*bands: str | None) -> str | None:
    present = [b for b in bands if b is not None]
    return max(present, key=BANDS.index) if present else None


@dataclass
class Assessment:
    condition: str                 # blood_sugar | heart | blood_pressure
    model_id: str
    model_version: str
    status: str                    # computed | insufficient | not_applicable
    band: str | None = None        # no_action | watch | discuss
    drivers: list[dict] = field(default_factory=list)  # {name, value} rows
    missing: list[str] = field(default_factory=list)   # machine keys
    inputs: dict = field(default_factory=dict)         # audit snapshot
    detail: dict = field(default_factory=dict)         # scores, trend, ...


class PredictionEngine(Protocol):
    name: str
    version: str

    def assess(self, inputs: PredictionInputs) -> list[Assessment]: ...


def _age(profile) -> int | None:
    if profile is None or profile.birth_year is None:
        return None
    return date.today().year - profile.birth_year


def _bmi(profile) -> float | None:
    if (profile is None or not profile.height_cm or not profile.weight_kg):
        return None
    return round(profile.weight_kg / (profile.height_cm / 100) ** 2, 1)


def _latest_ref(series: list[SeriesPoint]) -> tuple[float | None, float | None]:
    for p in reversed(series):
        if p.ref_low is not None or p.ref_high is not None:
            return p.ref_low, p.ref_high
    return None, None


def _run_trend(series: list[SeriesPoint]) -> trend.TrendResult | None:
    ref_low, ref_high = _latest_ref(series)
    return trend.project([(p.at, p.value) for p in series], ref_low, ref_high)


_TREND_BAND = {"stable": "no_action", "drifting": "watch", "outside": "discuss"}
_FINDRISC_BAND = {"low": "no_action", "slightly_elevated": "no_action",
                  "moderate": "watch", "high": "discuss",
                  "very_high": "discuss"}
_BP_BAND = {"normal": "no_action", "elevated": "watch", "stage_1": "watch",
            "stage_2": "discuss", "crisis": "discuss"}


class DeterministicEngine:
    """Tier 1: published risk scores + trend projection, nothing learned."""
    name = "deterministic"
    version = "v1"

    def assess(self, inputs: PredictionInputs) -> list[Assessment]:
        return [self._blood_sugar(inputs), self._heart(inputs),
                self._blood_pressure(inputs)]

    # -- blood sugar: FINDRISC (non-diabetics) + glucose/HbA1c trend --------
    def _blood_sugar(self, inputs: PredictionInputs) -> Assessment:
        p = inputs.profile
        a = Assessment(condition="blood_sugar", model_id=findrisc.MODEL_ID,
                       model_version=findrisc.MODEL_VERSION,
                       status="insufficient")
        age, bmi = _age(p), _bmi(p)
        needed = {"profile.birth_year": age, "profile.sex": getattr(p, "sex", None),
                  "profile.height_weight": bmi,
                  "profile.waist_cm": getattr(p, "waist_cm", None),
                  "profile.physical_activity": getattr(p, "physical_activity", None),
                  "profile.vegetables_daily": getattr(p, "vegetables_daily", None),
                  "profile.bp_medication": getattr(p, "bp_medication", None),
                  "profile.high_glucose_history": getattr(p, "high_glucose_history", None),
                  "profile.family_diabetes": getattr(p, "family_diabetes", None)}
        a.missing = [k for k, v in needed.items() if v is None]

        diagnosed = bool(p is not None and p.diabetes)
        score_band = None
        if diagnosed:
            a.status = "computed"
            a.detail["findrisc_skipped"] = "already diagnosed"
        elif not a.missing:
            r = findrisc.score(
                age=age, bmi=bmi, waist_cm=p.waist_cm, sex=p.sex,
                physical_activity=p.physical_activity,
                vegetables_daily=p.vegetables_daily,
                bp_medication=p.bp_medication,
                high_glucose_history=p.high_glucose_history,
                family_diabetes=p.family_diabetes)
            score_band = _FINDRISC_BAND[r.band]
            a.status = "computed"
            a.detail["findrisc"] = {"score": r.score, "band": r.band,
                                    "points": r.points}
            a.inputs.update({k: needed[k] for k in needed})
            top = sorted(r.points.items(), key=lambda kv: -kv[1])[:3]
            a.drivers += [{"name": f"findrisc.{k}", "value": v}
                          for k, v in top if v > 0]

        trend_band = None
        for label, series in (("glucose_fasting", inputs.glucose_fasting),
                              ("hba1c", inputs.hba1c)):
            t = _run_trend(series)
            if t is None:
                continue
            a.status = "computed"
            trend_band = worst(trend_band, _TREND_BAND[t.status])
            a.detail[f"trend.{label}"] = t.__dict__
            a.inputs[f"series.{label}"] = [
                (p_.at.isoformat(), p_.value) for p_ in series]
            if t.status != "stable":
                a.drivers.append({"name": f"trend.{label}",
                                  "value": t.status,
                                  "latest": t.latest})
        a.band = worst(score_band, trend_band) if a.status == "computed" else None
        if a.status == "computed" and a.band is None:
            # diagnosed diabetic with too little series data to trend
            a.status = "insufficient"
            a.missing.append("series.glucose")
        return a

    # -- heart: WHO 2019 CVD models (lab preferred) -------------------------
    def _heart(self, inputs: PredictionInputs) -> Assessment:
        p = inputs.profile
        a = Assessment(condition="heart", model_id=who_cvd.MODEL_ID_LAB,
                       model_version=who_cvd.MODEL_VERSION,
                       status="insufficient")
        age = _age(p)
        sex = getattr(p, "sex", None)
        smoker = getattr(p, "smoker", None)
        latest_bp = inputs.latest_bp()
        if age is None:
            a.missing.append("profile.birth_year")
        elif not (who_cvd.AGE_MIN <= age <= who_cvd.AGE_MAX):
            a.status = "not_applicable"
            a.detail["reason"] = f"age {age} outside {who_cvd.AGE_MIN}-{who_cvd.AGE_MAX}"
            return a
        if sex is None:
            a.missing.append("profile.sex")
        if smoker is None:
            a.missing.append("profile.smoker")
        if latest_bp is None:
            a.missing.append("blood_pressure")
        chol = inputs.total_chol[-1] if inputs.total_chol else None
        diabetes = getattr(p, "diabetes", None)
        bmi = _bmi(p)
        use_lab = (chol is not None and diabetes is not None)
        if not use_lab and bmi is None:
            a.missing.append("cholesterol_or_bmi")
        if a.missing:
            return a

        sbp = latest_bp.value
        if use_lab:
            chol_mmol = chol.value / who_cvd.MG_DL_PER_MMOL_CHOL
            risk = who_cvd.risk_lab(age=age, sex=sex, sbp=sbp,
                                    total_chol_mmol=round(chol_mmol, 3),
                                    smoking=smoker, diabetes=diabetes)
            a.inputs.update(total_chol_mgdl=chol.value, diabetes=diabetes)
        else:
            a.model_id = who_cvd.MODEL_ID_NONLAB
            risk = who_cvd.risk_nonlab(age=age, sex=sex, sbp=sbp, bmi=bmi,
                                       smoking=smoker)
            a.inputs.update(bmi=bmi)
        a.inputs.update(age=age, sex=sex, sbp=sbp, smoker=smoker)
        a.status = "computed"
        a.detail["risk_10yr"] = round(risk, 4)  # audit only, never shown
        a.band = ("no_action" if risk < 0.10
                  else "watch" if risk < 0.20 else "discuss")
        a.drivers.append({"name": "blood_pressure", "value": f"{sbp:.0f}",
                          "at": latest_bp.at.isoformat()})
        if use_lab:
            a.drivers.append({"name": "total_cholesterol",
                              "value": f"{chol.value:.0f} mg/dL"})
        if smoker:
            a.drivers.append({"name": "smoking", "value": "yes"})
        return a

    # -- blood pressure: banding of the latest reading ----------------------
    def _blood_pressure(self, inputs: PredictionInputs) -> Assessment:
        a = Assessment(condition="blood_pressure", model_id=bp_score.MODEL_ID,
                       model_version=bp_score.MODEL_VERSION,
                       status="insufficient")
        latest = inputs.latest_bp()
        if latest is None:
            a.missing.append("blood_pressure")
            return a
        r = bp_score.band(latest.value, latest.value2)
        a.status = "computed"
        a.band = _BP_BAND[r.category]
        a.detail["category"] = r.category
        a.detail["readings"] = len(inputs.bp)
        a.inputs.update(systolic=latest.value, diastolic=latest.value2,
                        at=latest.at.isoformat(), source=latest.source)
        a.drivers.append({"name": "bp_reading",
                          "value": (f"{latest.value:.0f}/{latest.value2:.0f}"
                                    if latest.value2 else f"{latest.value:.0f}"),
                          "at": latest.at.isoformat()})
        return a


def get_prediction_engine() -> PredictionEngine:
    """The engine GET /predictions runs. One value today; the learned tier
    (extended scope) adds a second literal the way extract_engine did."""
    assert get_settings().prediction_engine == "deterministic"
    return DeterministicEngine()
