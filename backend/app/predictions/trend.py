"""Least-squares trend projection for one analyte's time series.

Flags a value drifting toward (or already past) the edge of its printed
reference range - the PLAN.md section 7 tier-1 trend model. Needs >= 3
points; projects the fitted line PROJECT_DAYS ahead. Pure function, plain
math, no numpy - the series are tiny.
"""

from dataclasses import dataclass
from datetime import datetime

MODEL_ID = "trend-projection"
MODEL_VERSION = "v1"

MIN_POINTS = 3
PROJECT_DAYS = 90

STATUSES = ("stable", "drifting", "outside")


@dataclass(frozen=True)
class TrendResult:
    status: str              # stable | drifting | outside
    latest: float
    slope_per_30d: float
    projected: float         # value PROJECT_DAYS after the last point
    n_points: int
    crossing: str | None     # which bound is threatened: "low" | "high"


def project(points: list[tuple[datetime, float]], ref_low: float | None,
            ref_high: float | None) -> TrendResult | None:
    """points: (measured_at, value), any order. None when < MIN_POINTS or
    no usable bound - silence, not a guess."""
    if len(points) < MIN_POINTS or (ref_low is None and ref_high is None):
        return None
    pts = sorted(points)
    t0 = pts[0][0]
    xs = [(t - t0).total_seconds() / 86400 for t, _ in pts]
    ys = [v for _, v in pts]
    if xs[-1] - xs[0] < 1:  # all points effectively same-day: no time axis
        return None
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    latest = ys[-1]
    projected = my + slope * (xs[-1] + PROJECT_DAYS - mx)

    def outside(v: float) -> str | None:
        if ref_high is not None and v > ref_high:
            return "high"
        if ref_low is not None and v < ref_low:
            return "low"
        return None

    now_out = outside(latest)
    proj_out = outside(projected)
    if now_out:
        status, crossing = "outside", now_out
    elif proj_out:
        status, crossing = "drifting", proj_out
    else:
        status, crossing = "stable", None
    return TrendResult(status=status, latest=latest,
                       slope_per_30d=slope * 30, projected=projected,
                       n_points=n, crossing=crossing)
