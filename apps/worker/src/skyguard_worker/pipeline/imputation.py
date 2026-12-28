"""Uncertainty-weighted imputation blending temporal & spatial estimates (PRD §4).

Raw observations are NEVER modified — imputations are stored separately in ``imputations``.
"""

import math
from dataclasses import dataclass

_Z_90 = 1.6448536269514722  # 90% two-sided normal interval


@dataclass(frozen=True, slots=True)
class ImputationEstimate:
    parameter: str
    value: float
    low: float
    high: float
    method: str


def blend_temporal_spatial(
    parameter: str,
    *,
    temporal_pred: float | None,
    temporal_sigma: float | None,
    spatial_pred: float | None,
    spatial_sigma: float | None,
) -> ImputationEstimate | None:
    """Inverse-variance weighted blend returning value + 90% prediction interval."""
    has_t = (
        temporal_pred is not None
        and temporal_sigma is not None
        and math.isfinite(temporal_pred)
        and math.isfinite(temporal_sigma)
        and temporal_sigma > 0.0
    )
    has_s = (
        spatial_pred is not None
        and spatial_sigma is not None
        and math.isfinite(spatial_pred)
        and math.isfinite(spatial_sigma)
        and spatial_sigma > 0.0
    )

    if has_t and has_s:
        assert temporal_pred is not None and temporal_sigma is not None
        assert spatial_pred is not None and spatial_sigma is not None
        wt = 1.0 / (temporal_sigma * temporal_sigma)
        ws = 1.0 / (spatial_sigma * spatial_sigma)
        w_sum = wt + ws
        value = (wt * temporal_pred + ws * spatial_pred) / w_sum
        sigma = math.sqrt(1.0 / w_sum)
        method = "temporal_spatial_blend"
    elif has_s:
        assert spatial_pred is not None and spatial_sigma is not None
        value = spatial_pred
        sigma = spatial_sigma
        method = "spatial_only"
    elif has_t:
        assert temporal_pred is not None and temporal_sigma is not None
        value = temporal_pred
        sigma = temporal_sigma
        method = "temporal_only"
    else:
        return None

    low = value - _Z_90 * sigma
    high = value + _Z_90 * sigma
    # Clamp RH physically into [0, 100]
    if parameter == "rh_pct":
        value = max(0.0, min(100.0, value))
        low = max(0.0, min(100.0, low))
        high = max(0.0, min(100.0, high))

    return ImputationEstimate(
        parameter=parameter,
        value=round(value, 3),
        low=round(low, 3),
        high=round(high, 3),
        method=method,
    )
