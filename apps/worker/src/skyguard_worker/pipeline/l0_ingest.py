"""L0 Ingest check: schema, order, duplicates, gaps, sentinels, and unit mix-ups."""

import math

from skyguard_worker.pipeline.models import (
    EvidenceRecord,
    LayerResult,
    ObservationInput,
    StationContext,
)

SENTINEL_VALUES: frozenset[float] = frozenset({-999.0, -999.9, 999.9, -9999.0, 9999.0, 99999.0})


def _is_sentinel_or_nonfinite(val: float | None) -> bool:
    if val is None:
        return False
    if not math.isfinite(val):
        return True
    return val in SENTINEL_VALUES


def run_l0_ingest(
    obs: ObservationInput,
    history: list[ObservationInput],
    station: StationContext,
) -> LayerResult:
    """Deterministic packet-level integrity check (never mutates raw observation)."""
    evidence: list[EvidenceRecord] = []
    params: list[str] = []

    if obs.is_duplicate:
        evidence.append(EvidenceRecord(layer="L0", code="DUPLICATE_PACKET", value=1))
        return LayerResult(
            layer="L0",
            score=1.0,
            suggested_class="corrupt",
            parameters=(),
            evidence=tuple(evidence),
        )

    if obs.is_out_of_order or (history and obs.ts < history[-1].ts):
        evidence.append(
            EvidenceRecord(layer="L0", code="OUT_OF_ORDER_PACKET", value=obs.ts.isoformat())
        )
        return LayerResult(
            layer="L0",
            score=0.9,
            suggested_class="corrupt",
            parameters=(),
            evidence=tuple(evidence),
        )

    # All three measured parameters absent -> communication gap
    if obs.t_c is None and obs.p_hpa is None and obs.rh_pct is None:
        evidence.append(EvidenceRecord(layer="L0", code="COMM_GAP_ALL_MISSING", value=3))
        return LayerResult(
            layer="L0",
            score=1.0,
            suggested_class="comm_gap",
            parameters=("t_c", "p_hpa", "rh_pct"),
            evidence=tuple(evidence),
        )

    # Sentinel / non-finite values
    checks: list[tuple[str, float | None]] = [
        ("t_c", obs.t_c),
        ("p_hpa", obs.p_hpa),
        ("rh_pct", obs.rh_pct),
    ]
    for name, val in checks:
        if _is_sentinel_or_nonfinite(val):
            params.append(name)
            evidence.append(
                EvidenceRecord(
                    layer="L0",
                    code="SENTINEL_OR_NONFINITE",
                    value=str(val),
                    parameter=name,
                )
            )

    if params:
        return LayerResult(
            layer="L0",
            score=1.0,
            suggested_class="corrupt",
            parameters=tuple(params),
            evidence=tuple(evidence),
        )

    # Unit mix-up heuristics (e.g. Pa instead of hPa, °F instead of °C in Indian range)
    if obs.p_hpa is not None and obs.p_hpa > 5000.0:
        evidence.append(
            EvidenceRecord(
                layer="L0",
                code="UNIT_MIXUP_PA_VS_HPA",
                value=round(obs.p_hpa, 2),
                parameter="p_hpa",
            )
        )
        return LayerResult(
            layer="L0",
            score=1.0,
            suggested_class="corrupt",
            parameters=("p_hpa",),
            evidence=tuple(evidence),
        )

    if obs.t_c is not None and obs.t_c > 65.0:
        evidence.append(
            EvidenceRecord(
                layer="L0",
                code="UNIT_MIXUP_F_VS_C",
                value=round(obs.t_c, 2),
                parameter="t_c",
            )
        )
        return LayerResult(
            layer="L0",
            score=1.0,
            suggested_class="corrupt",
            parameters=("t_c",),
            evidence=tuple(evidence),
        )

    # Detect timestamp gap (> 2x expected cadence) as informational warning
    gap_detected = False
    if history:
        dt_s = (obs.ts - history[-1].ts).total_seconds()
        if dt_s > station.cadence_s * 2.5:
            gap_detected = True
            evidence.append(
                EvidenceRecord(layer="L0", code="TIMESTAMP_GAP_S", value=round(dt_s, 1))
            )

    return LayerResult(
        layer="L0",
        score=0.25 if gap_detected else 0.0,
        suggested_class="normal",
        parameters=(),
        evidence=tuple(evidence),
    )
