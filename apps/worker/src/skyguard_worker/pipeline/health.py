"""Sensor health scoring (0–100), two-sided CUSUM drift detection & OOT projection.

Domain rule (PRD §4):
- Show estimated days-to-out-of-tolerance as a range ONLY when the linear trend is
  statistically clear (|t_stat| >= 2.5 and sufficient samples).
"""

import math
from dataclasses import dataclass

DEFAULT_TOLERANCE: dict[str, float] = {
    "t_c": 3.0,
    "p_hpa": 4.0,
    "rh_pct": 12.0,
}


@dataclass(frozen=True, slots=True)
class SensorHealthResult:
    station_id: str
    parameter: str
    score: float  # 0..100
    fault_rate: float
    bias: float
    noise_ratio: float
    cusum_pos: float
    cusum_neg: float
    drift_detected: bool
    drift_rate_per_day: float | None
    days_to_oot_low: int | None
    days_to_oot_high: int | None


def compute_cusum_drift(
    residuals: list[float],
    *,
    sigma: float = 0.6,
    k_sigma: float = 0.5,
    h_sigma: float = 5.0,
) -> tuple[float, float, bool, int | None]:
    """Two-sided tabular CUSUM returning (s_pos, s_neg, triggered, first_alarm_idx)."""
    safe_sigma = max(sigma, 1e-3)
    k = k_sigma * safe_sigma
    h = h_sigma * safe_sigma
    s_pos = 0.0
    s_neg = 0.0
    first_idx: int | None = None
    for i, r in enumerate(residuals):
        if not math.isfinite(r):
            continue
        s_pos = max(0.0, s_pos + r - k)
        s_neg = max(0.0, s_neg - r - k)
        if first_idx is None and (s_pos > h or s_neg > h):
            first_idx = i
    return s_pos, s_neg, first_idx is not None, first_idx


def estimate_linear_drift_per_day(
    residuals: list[float],
    *,
    cadence_s: int = 3600,
    min_samples: int = 48,
    min_t_stat: float = 2.5,
) -> tuple[float | None, float | None]:
    """Fit OLS residual = a + b * day returning (slope_per_day, slope_se) if significant."""
    points = [
        (i * cadence_s / 86400.0, r)
        for i, r in enumerate(residuals)
        if math.isfinite(r)
    ]
    n = len(points)
    if n < min_samples:
        return None, None
    mean_x = sum(x for x, _y in points) / n
    mean_y = sum(y for _x, y in points) / n
    sxx = sum((x - mean_x) ** 2 for x, _y in points)
    if sxx <= 1e-9:
        return None, None
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in points)
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    sse = sum((y - (intercept + slope * x)) ** 2 for x, y in points)
    mse = sse / max(n - 2, 1)
    se_slope = math.sqrt(max(mse / sxx, 0.0))
    if se_slope <= 1e-9:
        return (slope, 0.0) if abs(slope) > 1e-6 else (None, None)
    t_stat = abs(slope) / se_slope
    if t_stat < min_t_stat:
        return None, None
    return slope, se_slope


def evaluate_sensor_health(
    station_id: str,
    parameter: str,
    residuals: list[float],
    recent_fault_flags: list[bool],
    *,
    baseline_sigma: float = 0.8,
    cadence_s: int = 3600,
    tolerance: float | None = None,
) -> SensorHealthResult:
    """Compute daily 0–100 sensor health score, CUSUM drift flag, and OOT day range."""
    finite_r = [r for r in residuals if math.isfinite(r)]
    fault_rate = (
        sum(1 for f in recent_fault_flags if f) / len(recent_fault_flags)
        if recent_fault_flags
        else 0.0
    )
    bias = (sum(finite_r) / len(finite_r)) if finite_r else 0.0
    std_r = (
        math.sqrt(sum((r - bias) ** 2 for r in finite_r) / len(finite_r))
        if len(finite_r) >= 2
        else baseline_sigma
    )
    noise_ratio = std_r / max(baseline_sigma, 1e-3)

    tol = tolerance if tolerance is not None else DEFAULT_TOLERANCE.get(parameter, 3.0)
    # Health penalty composition (bounded cleanly to [0, 100])
    penalty_faults = min(45.0, fault_rate * 120.0)
    penalty_bias = min(35.0, (abs(bias) / tol) * 35.0)
    penalty_noise = min(20.0, max(0.0, noise_ratio - 1.2) * 10.0)
    score = round(max(0.0, min(100.0, 100.0 - penalty_faults - penalty_bias - penalty_noise)), 1)

    s_pos, s_neg, triggered, _first_idx = compute_cusum_drift(
        finite_r, sigma=max(baseline_sigma * 0.75, 0.2)
    )
    slope, se_slope = estimate_linear_drift_per_day(finite_r, cadence_s=cadence_s)

    oot_low: int | None = None
    oot_high: int | None = None
    if slope is not None and se_slope is not None and abs(slope) > 1e-4:
        # Estimate remaining margin toward tolerance limit in direction of slope
        current_offset = bias
        if slope > 0.0:
            remaining = tol - current_offset
            fast_slope = slope + 1.645 * se_slope
            slow_slope = max(1e-4, slope - 1.645 * se_slope)
        else:
            remaining = tol + current_offset
            fast_slope = abs(slope) + 1.645 * se_slope
            slow_slope = max(1e-4, abs(slope) - 1.645 * se_slope)

        if remaining <= 0.0:
            oot_low, oot_high = 0, 0
        else:
            oot_low = max(0, int(math.floor(remaining / fast_slope)))
            oot_high = max(oot_low, int(math.ceil(remaining / slow_slope)))

    return SensorHealthResult(
        station_id=station_id,
        parameter=parameter,
        score=score,
        fault_rate=round(fault_rate, 4),
        bias=round(bias, 3),
        noise_ratio=round(noise_ratio, 3),
        cusum_pos=round(s_pos, 3),
        cusum_neg=round(s_neg, 3),
        drift_detected=triggered,
        drift_rate_per_day=round(slope, 4) if slope is not None else None,
        days_to_oot_low=oot_low,
        days_to_oot_high=oot_high,
    )
