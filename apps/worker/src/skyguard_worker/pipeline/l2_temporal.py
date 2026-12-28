"""L2 Temporal check: harmonic baseline (annual, 24 h, 12 h tropical pressure tide).

Pure-Python ridge-regularized linear least squares (no heavy runtime dependency) so the
worker stays lightweight and portable to browser JS and ESP32 C++.
"""

import math
import statistics
from dataclasses import dataclass
from datetime import datetime

from skyguard_worker.pipeline.models import (
    EvidenceRecord,
    LayerResult,
    ObservationInput,
)


def _harmonic_features(ts: datetime, lon: float) -> list[float]:
    """Basis: [1, sin/cos annual, sin/cos 24h solar, sin/cos 12h pressure tide]."""
    doy = float(ts.timetuple().tm_yday)
    local_hour = ts.hour + ts.minute / 60.0 + ts.second / 3600.0 + lon / 15.0
    w_ann = 2.0 * math.pi * doy / 365.25
    w_24 = 2.0 * math.pi * local_hour / 24.0
    w_12 = 2.0 * math.pi * local_hour / 12.0
    return [
        1.0,
        math.sin(w_ann),
        math.cos(w_ann),
        math.sin(w_24),
        math.cos(w_24),
        math.sin(w_12),
        math.cos(w_12),
    ]


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Small (7x7) Gaussian elimination with partial pivoting."""
    n = len(rhs)
    aug = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            return None
        aug[col], aug[pivot] = aug[pivot], aug[col]
        piv_val = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= piv_val
        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            for j in range(col, n + 1):
                aug[r][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


@dataclass(frozen=True, slots=True)
class HarmonicModel:
    coeffs: tuple[float, ...]
    residual_scale: float  # MAD-based robust sigma
    n_samples: int

    def predict(self, ts: datetime, lon: float) -> float:
        feats = _harmonic_features(ts, lon)
        return sum(c * f for c, f in zip(self.coeffs, feats, strict=True))


def fit_harmonic_model(
    timestamps: list[datetime],
    values: list[float],
    lon: float,
    *,
    ridge: float = 1e-2,
    min_samples: int = 48,
    min_scale: float = 0.5,
) -> HarmonicModel | None:
    """Fit harmonic baseline via ridge OLS (never fails on short or constant spans)."""
    pairs = [(t, v) for t, v in zip(timestamps, values, strict=True) if math.isfinite(v)]
    if len(pairs) < min_samples:
        return None

    dim = 7
    xtx = [[0.0] * dim for _ in range(dim)]
    xty = [0.0] * dim
    for ts, y in pairs:
        f = _harmonic_features(ts, lon)
        for i in range(dim):
            xty[i] += f[i] * y
            fi = f[i]
            for j in range(dim):
                xtx[i][j] += fi * f[j]
    for i in range(1, dim):
        xtx[i][i] += ridge

    solved = _solve_linear(xtx, xty)
    if solved is None:
        return None

    residuals = [
        y - sum(c * f for c, f in zip(solved, _harmonic_features(ts, lon), strict=True))
        for ts, y in pairs
    ]
    med = statistics.median(residuals)
    mad = statistics.median(abs(r - med) for r in residuals)
    robust_sigma = max(1.4826 * mad, min_scale)
    return HarmonicModel(coeffs=tuple(solved), residual_scale=robust_sigma, n_samples=len(pairs))


@dataclass(frozen=True, slots=True)
class StationHarmonicState:
    t_model: HarmonicModel | None = None
    p_model: HarmonicModel | None = None
    rh_model: HarmonicModel | None = None


def run_l2_temporal(
    obs: ObservationInput,
    lon: float,
    state: StationHarmonicState | None,
    recent_residuals: dict[str, list[float]] | None = None,
    *,
    z_threshold: float = 4.8,
    drift_mean_z: float = 2.0,
) -> LayerResult:
    """Score current reading against fitted annual/24h/12h harmonics."""
    if state is None:
        return LayerResult(
            layer="L2",
            score=0.0,
            suggested_class="normal",
            parameters=(),
            evidence=(),
            details={"cold_start": True},
        )

    evidence: list[EvidenceRecord] = []
    flagged_params: list[str] = []
    max_z = 0.0
    residuals_out: dict[str, float] = {}
    drift_params: list[str] = []

    checks: list[tuple[str, float | None, HarmonicModel | None]] = [
        ("t_c", obs.t_c, state.t_model),
        ("p_hpa", obs.p_hpa, state.p_model),
        ("rh_pct", obs.rh_pct, state.rh_model),
    ]
    for param, value, model in checks:
        if value is None or model is None:
            continue
        expected = model.predict(obs.ts, lon)
        residual = value - expected
        z = residual / model.residual_scale
        residuals_out[param] = z
        abs_z = abs(z)

        if abs_z >= z_threshold:
            flagged_params.append(param)
            max_z = max(max_z, abs_z)
            evidence.append(
                EvidenceRecord(
                    layer="L2",
                    code="TEMPORAL_RESIDUAL_HIGH",
                    value=round(z, 2),
                    parameter=param,
                )
            )
        elif recent_residuals and param in recent_residuals:
            tail = [*recent_residuals[param][-23:], z]
            if len(tail) >= 12:
                mean_z = sum(tail) / len(tail)
                if abs(mean_z) >= drift_mean_z:
                    drift_params.append(param)
                    max_z = max(max_z, abs(mean_z) + 1.0)
                    evidence.append(
                        EvidenceRecord(
                            layer="L2",
                            code="TEMPORAL_SUSTAINED_OFFSET",
                            value=round(mean_z, 2),
                            parameter=param,
                        )
                    )

    if flagged_params:
        score = min(1.0, 0.55 + 0.08 * (max_z - z_threshold))
        return LayerResult(
            layer="L2",
            score=score,
            suggested_class="spike" if max_z >= z_threshold + 1.5 else "step_bias",
            parameters=tuple(flagged_params),
            evidence=tuple(evidence),
            details={"residuals_z": residuals_out},
        )

    if drift_params:
        score = min(0.85, 0.45 + 0.1 * (max_z - drift_mean_z))
        return LayerResult(
            layer="L2",
            score=score,
            suggested_class="drift",
            parameters=tuple(drift_params),
            evidence=tuple(evidence),
            details={"residuals_z": residuals_out},
        )

    return LayerResult(
        layer="L2",
        score=0.0,
        suggested_class="normal",
        parameters=(),
        evidence=(),
        details={"residuals_z": residuals_out},
    )
