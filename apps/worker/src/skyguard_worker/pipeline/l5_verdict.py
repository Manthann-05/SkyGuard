"""L5 Verdict fusion: exported LightGBM JSON trees, isotonic calibration & conformal gate.

Pure-Python inference runtime so ``skyguard-worker`` runs exact LightGBM predictions
without requiring native OpenMP/LightGBM binaries in the container.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skyguard_worker.pipeline.models import LayerResult

L5_CLASSES: tuple[str, ...] = (
    "normal",
    "weather_event",
    "spike",
    "frozen",
    "drift",
    "step_bias",
    "noise_burst",
    "comm_gap",
    "corrupt",
)

L5_FEATURE_NAMES: tuple[str, ...] = (
    "l0_score",
    "l1_score",
    "l2_score",
    "l3_score",
    "l4_score",
    "l2_abs_z_t",
    "l2_abs_z_p",
    "l2_abs_z_rh",
    "l3_err_t",
    "l3_err_p",
    "l3_err_rh",
    "l3_noise_ratio",
    "l4_abs_z_t",
    "l4_abs_z_p",
    "l4_abs_z_rh",
    "l4_neighbours",
    "l4_coherence",
    "is_comm_gap",
    "is_corrupt_rule",
    "is_frozen_rule",
    "is_spike_rule",
)


@dataclass(frozen=True, slots=True)
class L5FusionModel:
    classes: tuple[str, ...]
    feature_names: tuple[str, ...]
    trees: list[dict[str, Any]]  # LightGBM tree_info list
    num_class: int
    isotonic_x: tuple[float, ...]
    isotonic_y: tuple[float, ...]
    conformal_threshold: float
    version: str = "l5-lgbm-conformal-v1"


def load_l5_model_json(path: Path) -> L5FusionModel | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    lgbm_dump = data["lgbm_dump"]
    classes = tuple(str(c) for c in data["classes"])
    iso = data["isotonic"]
    return L5FusionModel(
        classes=classes,
        feature_names=tuple(str(f) for f in data["feature_names"]),
        trees=list(lgbm_dump["tree_info"]),
        num_class=len(classes),
        isotonic_x=tuple(float(v) for v in iso["x"]),
        isotonic_y=tuple(float(v) for v in iso["y"]),
        conformal_threshold=float(data["conformal_threshold"]),
        version=str(data.get("version", "l5-lgbm-conformal-v1")),
    )


def _eval_tree(node: dict[str, Any], features: list[float]) -> float:
    while "leaf_value" not in node:
        feat_idx = int(node["split_feature"])
        threshold = float(node["threshold"])
        val = features[feat_idx]
        go_left = bool(node.get("default_left", True)) if math.isnan(val) else val <= threshold
        node = node["left_child"] if go_left else node["right_child"]
    return float(node["leaf_value"])


def _softmax(logits: list[float]) -> list[float]:
    m = max(logits)
    exps = [math.exp(v - m) for v in logits]
    s = sum(exps)
    return [e / s for e in exps] if s > 0.0 else [1.0 / len(logits)] * len(logits)


def _isotonic_calibrate(raw_p: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
    """Piecewise linear interpolation matching sklearn IsotonicRegression.predict."""
    if not xs or not ys:
        return raw_p
    if raw_p <= xs[0]:
        return ys[0]
    if raw_p >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if raw_p <= xs[i]:
            x0, x1 = xs[i - 1], xs[i]
            y0, y1 = ys[i - 1], ys[i]
            if x1 == x0:
                return y1
            alpha = (raw_p - x0) / (x1 - x0)
            return y0 + alpha * (y1 - y0)
    return ys[-1]


def build_l5_feature_vector(
    l0: LayerResult,
    l1: LayerResult,
    l2: LayerResult,
    l3: LayerResult,
    l4: LayerResult,
) -> list[float]:
    l2_res = l2.details.get("residuals_z", {})
    l3_err = l3.details.get("channel_errors", {})
    l4_z = l4.details.get("spatial_z", {})
    return [
        l0.score,
        l1.score,
        l2.score,
        l3.score,
        l4.score,
        abs(float(l2_res.get("t_c", 0.0))),
        abs(float(l2_res.get("p_hpa", 0.0))),
        abs(float(l2_res.get("rh_pct", 0.0))),
        float(l3_err.get("t_c", 0.0)),
        float(l3_err.get("p_hpa", 0.0)),
        float(l3_err.get("rh_pct", 0.0)),
        float(l3.details.get("noise_ratio", 0.0)),
        abs(float(l4_z.get("t_c", 0.0))),
        abs(float(l4_z.get("p_hpa", 0.0))),
        abs(float(l4_z.get("rh_pct", 0.0))),
        float(l4.details.get("neighbours_used", 0)),
        float(l4.details.get("coherence_score", 0.0)),
        1.0 if l0.suggested_class == "comm_gap" else 0.0,
        1.0 if (l0.suggested_class == "corrupt" or l1.suggested_class == "corrupt") else 0.0,
        1.0 if l1.suggested_class == "frozen" else 0.0,
        1.0 if l1.suggested_class == "spike" else 0.0,
    ]


def predict_l5_model(
    features: list[float],
    model: L5FusionModel,
) -> tuple[str, float, float, dict[str, float]]:
    """Return (verdict_class, calibrated_confidence, anomaly_prob, class_probs)."""
    logits = [0.0] * model.num_class
    for i, tree in enumerate(model.trees):
        cls_idx = i % model.num_class
        logits[cls_idx] += _eval_tree(tree["tree_structure"], features)
    probs = _softmax(logits)
    prob_map = {model.classes[i]: probs[i] for i in range(model.num_class)}

    best_idx = max(range(model.num_class), key=lambda i: probs[i])
    best_class = model.classes[best_idx]
    best_prob = probs[best_idx]

    raw_anom_p = 1.0 - prob_map.get("normal", 0.0) - prob_map.get("weather_event", 0.0)
    raw_anom_p = min(1.0, max(0.0, raw_anom_p))
    cal_anom_p = _isotonic_calibrate(raw_anom_p, model.isotonic_x, model.isotonic_y)

    # Apply split conformal gate: avoid forcing an anomaly label when below threshold
    if (
        best_class not in {"normal", "weather_event"}
        and cal_anom_p < model.conformal_threshold
    ):
        return "uncertain", min(0.60, max(0.35, cal_anom_p)), cal_anom_p, prob_map

    conf = cal_anom_p if best_class not in {"normal", "weather_event"} else best_prob
    return best_class, min(0.99, max(0.50, conf)), cal_anom_p, prob_map


def fuse_l0_l4_deterministic(
    l0: LayerResult,
    l1: LayerResult,
    l2: LayerResult,
    l3: LayerResult,
    l4: LayerResult,
) -> tuple[str, float, list[str]]:
    """Rule-informed fusion combining L0–L4 when no trained L5 artifact is loaded."""
    if l0.suggested_class != "normal":
        return l0.suggested_class, min(0.99, max(0.80, l0.score)), list(l0.parameters)
    if l1.suggested_class in {"corrupt", "frozen"}:
        return l1.suggested_class, min(0.99, max(0.80, l1.score)), list(l1.parameters)

    # Weather-event protection: if neighbours agree coherently on extreme reading,
    # override isolated L1 spike/L2 residual flags as genuine weather_event.
    if l4.suggested_class == "weather_event":
        return "weather_event", min(0.95, max(0.70, l4.score)), list(l4.parameters)

    if l1.suggested_class == "spike":
        return "spike", min(0.99, max(0.72, l1.score)), list(l1.parameters)

    # L3 noise burst takes priority over generic offset
    if l3.suggested_class == "noise_burst":
        return "noise_burst", min(0.95, max(0.68, l3.score)), list(l3.parameters)

    # Local spatial disagreement corroborates or uncovers step_bias / drift
    if l4.suggested_class == "step_bias":
        if l2.suggested_class == "drift":
            return "drift", min(0.96, max(0.75, 0.5 * l2.score + 0.5 * l4.score)), list(
                l4.parameters or l2.parameters
            )
        return "step_bias", min(0.97, max(0.74, l4.score)), list(l4.parameters)

    # Neighbours offline + ambiguous temporal/multivariate hit -> uncertain
    if l4.suggested_class == "uncertain":
        if l2.suggested_class != "normal" or l3.suggested_class != "normal":
            params = list(dict.fromkeys([*l2.parameters, *l3.parameters]))
            return "uncertain", 0.52, params
        return "normal", 0.62, []

    if l2.suggested_class == "drift":
        return "drift", min(0.90, max(0.62, l2.score)), list(l2.parameters)
    if l2.suggested_class != "normal":
        return l2.suggested_class, min(0.92, max(0.64, l2.score)), list(l2.parameters)
    if l3.suggested_class != "normal":
        return l3.suggested_class, min(0.88, max(0.58, l3.score)), list(l3.parameters)

    return "normal", 0.90 if int(l4.details.get("neighbours_used", 0)) > 0 else 0.78, []
