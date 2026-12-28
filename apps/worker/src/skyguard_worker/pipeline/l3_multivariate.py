"""L3 Multivariate check: 1D convolutional autoencoder on a 24 h T/P/RH window.

Pure-Python forward pass matching the NumPy trainer in ``skyguard_ml.train.l3_autoencoder``.
Architecture (~359 weights, ~1.4 KB float32):
  Input (24, 3)
  -> Conv1D(3->8, k=3, pad=1, ReLU)
  -> MaxPool1D(2) -> (12, 8)
  -> Conv1D(8->4, k=3, pad=1, ReLU) -> (12, 4)
  -> Upsample1D(2) -> (24, 4)
  -> Conv1D(4->8, k=3, pad=1, ReLU) -> (24, 8)
  -> Conv1D(8->3, k=3, pad=1, linear) -> (24, 3)
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skyguard_worker.pipeline.models import EvidenceRecord, LayerResult, ObservationInput

WINDOW_LEN = 24
N_CHANNELS = 3
CHANNEL_NAMES: tuple[str, str, str] = ("t_c", "p_hpa", "rh_pct")


@dataclass(frozen=True, slots=True)
class Conv1DWeights:
    # Shape: [out_ch][in_ch][kernel_size]
    weight: tuple[tuple[tuple[float, ...], ...], ...]
    bias: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class AutoencoderModel:
    means: tuple[float, float, float]
    stds: tuple[float, float, float]
    conv1: Conv1DWeights  # 3 -> 8
    conv2: Conv1DWeights  # 8 -> 4
    conv3: Conv1DWeights  # 4 -> 8
    conv4: Conv1DWeights  # 8 -> 3
    err_threshold: float  # 99th percentile MSE on clean calibration windows
    channel_thresholds: tuple[float, float, float]
    version: str = "l3-conv1d-ae-v1"

    def parameter_count(self) -> int:
        total = 0
        for layer in (self.conv1, self.conv2, self.conv3, self.conv4):
            out_c = len(layer.weight)
            in_c = len(layer.weight[0])
            k = len(layer.weight[0][0])
            total += out_c * in_c * k + out_c
        return total


def _to_conv_weights(obj: dict[str, Any]) -> Conv1DWeights:
    w_raw = obj["weight"]
    b_raw = obj["bias"]
    w = tuple(
        tuple(tuple(float(v) for v in kern) for kern in out_ch) for out_ch in w_raw
    )
    b = tuple(float(v) for v in b_raw)
    return Conv1DWeights(weight=w, bias=b)


def load_autoencoder_json(path: Path) -> AutoencoderModel | None:
    """Load exported L3 autoencoder JSON weights if present and valid."""
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    means = (float(data["means"][0]), float(data["means"][1]), float(data["means"][2]))
    stds = (
        max(float(data["stds"][0]), 1e-3),
        max(float(data["stds"][1]), 1e-3),
        max(float(data["stds"][2]), 1e-3),
    )
    ch_th = data["channel_thresholds"]
    return AutoencoderModel(
        means=means,
        stds=stds,
        conv1=_to_conv_weights(data["conv1"]),
        conv2=_to_conv_weights(data["conv2"]),
        conv3=_to_conv_weights(data["conv3"]),
        conv4=_to_conv_weights(data["conv4"]),
        err_threshold=max(float(data["err_threshold"]), 1e-4),
        channel_thresholds=(
            max(float(ch_th[0]), 1e-4),
            max(float(ch_th[1]), 1e-4),
            max(float(ch_th[2]), 1e-4),
        ),
        version=str(data.get("version", "l3-conv1d-ae-v1")),
    )


def _conv1d_pad1(
    x: list[list[float]],
    layer: Conv1DWeights,
    *,
    relu: bool,
) -> list[list[float]]:
    """Conv1D with kernel=3, padding=1, stride=1 over input shape [length][in_ch]."""
    length = len(x)
    out_c = len(layer.weight)
    in_c = len(layer.weight[0])
    out: list[list[float]] = []
    for t in range(length):
        row: list[float] = []
        for oc in range(out_c):
            acc = layer.bias[oc]
            w_oc = layer.weight[oc]
            for ic in range(in_c):
                w_ic = w_oc[ic]
                if t > 0:
                    acc += x[t - 1][ic] * w_ic[0]
                acc += x[t][ic] * w_ic[1]
                if t + 1 < length:
                    acc += x[t + 1][ic] * w_ic[2]
            row.append(acc if (not relu or acc > 0.0) else 0.0)
        out.append(row)
    return out


def _maxpool2(x: list[list[float]]) -> list[list[float]]:
    length = len(x)
    channels = len(x[0])
    out: list[list[float]] = []
    for t in range(0, length, 2):
        a = x[t]
        b = x[t + 1] if t + 1 < length else a
        out.append([a[c] if a[c] >= b[c] else b[c] for c in range(channels)])
    return out


def _upsample2(x: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for row in x:
        out.append(row[:])
        out.append(row[:])
    return out


def reconstruct_window(
    window: list[tuple[float, float, float]],
    model: AutoencoderModel,
) -> tuple[list[list[float]], list[list[float]]]:
    """Return (normalized_input, normalized_reconstruction) of shape [24][3]."""
    norm_in: list[list[float]] = [
        [
            (row[0] - model.means[0]) / model.stds[0],
            (row[1] - model.means[1]) / model.stds[1],
            (row[2] - model.means[2]) / model.stds[2],
        ]
        for row in window
    ]
    h1 = _conv1d_pad1(norm_in, model.conv1, relu=True)
    p1 = _maxpool2(h1)
    h2 = _conv1d_pad1(p1, model.conv2, relu=True)
    u1 = _upsample2(h2)
    h3 = _conv1d_pad1(u1, model.conv3, relu=True)
    recon = _conv1d_pad1(h3, model.conv4, relu=False)
    return norm_in, recon


def _window_from_history(
    obs: ObservationInput,
    history: list[ObservationInput],
) -> list[tuple[float, float, float]] | None:
    seq = [*history[-(WINDOW_LEN - 1) :], obs]
    if len(seq) < WINDOW_LEN:
        return None
    out: list[tuple[float, float, float]] = []
    for item in seq[-WINDOW_LEN:]:
        if item.t_c is None or item.p_hpa is None or item.rh_pct is None:
            return None
        if not (
            math.isfinite(item.t_c)
            and math.isfinite(item.p_hpa)
            and math.isfinite(item.rh_pct)
        ):
            return None
        out.append((item.t_c, item.p_hpa, item.rh_pct))
    return out


def _high_freq_noise_score(window: list[tuple[float, float, float]]) -> tuple[float, list[str]]:
    """Secondary difference ratio detecting high-frequency variance bursts."""
    # Typical clean 2nd-difference scales for hourly Indian AWS data
    scales = (1.6, 1.1, 6.0)
    flagged: list[str] = []
    max_ratio = 0.0
    for ch_idx, (name, scale) in enumerate(zip(CHANNEL_NAMES, scales, strict=True)):
        vals = [row[ch_idx] for row in window]
        d2 = [vals[i] - 2.0 * vals[i - 1] + vals[i - 2] for i in range(2, len(vals))]
        recent_rms = math.sqrt(sum(v * v for v in d2[-8:]) / 8.0)
        ratio = recent_rms / scale
        max_ratio = max(max_ratio, ratio)
        if ratio >= 2.6:
            flagged.append(name)
    return max_ratio, flagged


def run_l3_multivariate(
    obs: ObservationInput,
    history: list[ObservationInput],
    model: AutoencoderModel | None = None,
) -> LayerResult:
    """Score 24 h multivariate T/P/RH window via 1D Conv Autoencoder reconstruction error."""
    window = _window_from_history(obs, history)
    if window is None:
        return LayerResult(
            layer="L3",
            score=0.0,
            suggested_class="normal",
            parameters=(),
            evidence=(),
            details={
                "window_ready": False,
                "channel_errors": {"t_c": 0.0, "p_hpa": 0.0, "rh_pct": 0.0},
            },
        )

    noise_ratio, noise_params = _high_freq_noise_score(window)
    evidence: list[EvidenceRecord] = []

    if model is None:
        # Lightweight deterministic fallback when AE weights are not yet loaded
        if noise_params:
            for p_name in noise_params:
                evidence.append(
                    EvidenceRecord(
                        layer="L3",
                        code="MULTIVARIATE_NOISE_BURST",
                        value=round(noise_ratio, 2),
                        parameter=p_name,
                    )
                )
            score = min(1.0, 0.55 + 0.12 * (noise_ratio - 2.6))
            return LayerResult(
                layer="L3",
                score=score,
                suggested_class="noise_burst",
                parameters=tuple(noise_params),
                evidence=tuple(evidence),
                details={
                    "window_ready": True,
                    "ae_loaded": False,
                    "noise_ratio": round(noise_ratio, 3),
                    "channel_errors": {"t_c": 0.0, "p_hpa": 0.0, "rh_pct": 0.0},
                },
            )
        return LayerResult(
            layer="L3",
            score=0.0,
            suggested_class="normal",
            parameters=(),
            evidence=(),
            details={
                "window_ready": True,
                "ae_loaded": False,
                "noise_ratio": round(noise_ratio, 3),
                "channel_errors": {"t_c": 0.0, "p_hpa": 0.0, "rh_pct": 0.0},
            },
        )

    norm_in, recon = reconstruct_window(window, model)
    # Weight recent tail slightly more heavily so sudden onset is caught quickly
    ch_errors: list[float] = []
    for c in range(N_CHANNELS):
        full_mse = sum((norm_in[t][c] - recon[t][c]) ** 2 for t in range(WINDOW_LEN)) / WINDOW_LEN
        tail_mse = sum(
            (norm_in[t][c] - recon[t][c]) ** 2 for t in range(WINDOW_LEN - 6, WINDOW_LEN)
        ) / 6.0
        ch_errors.append(0.4 * full_mse + 0.6 * tail_mse)

    total_err = sum(ch_errors) / N_CHANNELS
    ratio = total_err / model.err_threshold
    channel_dict = {
        CHANNEL_NAMES[c]: round(ch_errors[c], 4) for c in range(N_CHANNELS)
    }

    flagged_params = [
        CHANNEL_NAMES[c]
        for c in range(N_CHANNELS)
        if ch_errors[c] > model.channel_thresholds[c]
    ]

    if noise_params:
        for p_name in noise_params:
            evidence.append(
                EvidenceRecord(
                    layer="L3",
                    code="MULTIVARIATE_NOISE_BURST",
                    value=round(noise_ratio, 2),
                    parameter=p_name,
                )
            )
        return LayerResult(
            layer="L3",
            score=min(1.0, 0.58 + 0.1 * (noise_ratio - 2.6)),
            suggested_class="noise_burst",
            parameters=tuple(noise_params),
            evidence=tuple(evidence),
            details={
                "window_ready": True,
                "ae_loaded": True,
                "total_error": round(total_err, 4),
                "error_ratio": round(ratio, 3),
                "noise_ratio": round(noise_ratio, 3),
                "channel_errors": channel_dict,
            },
        )

    if ratio >= 1.0 or flagged_params:
        # Score scales smoothly across threshold boundary
        score = min(1.0, 0.50 + 0.18 * max(ratio - 1.0, 0.0))
        params_out = tuple(flagged_params) if flagged_params else (
            CHANNEL_NAMES[max(range(N_CHANNELS), key=lambda i: ch_errors[i])],
        )
        for p_name in params_out:
            evidence.append(
                EvidenceRecord(
                    layer="L3",
                    code="AE_RECON_ERROR_HIGH",
                    value=channel_dict[p_name],
                    parameter=p_name,
                )
            )
        suggested = "noise_burst" if noise_ratio >= 2.1 else "step_bias"
        return LayerResult(
            layer="L3",
            score=score,
            suggested_class=suggested,
            parameters=params_out,
            evidence=tuple(evidence),
            details={
                "window_ready": True,
                "ae_loaded": True,
                "total_error": round(total_err, 4),
                "error_ratio": round(ratio, 3),
                "noise_ratio": round(noise_ratio, 3),
                "channel_errors": channel_dict,
            },
        )

    return LayerResult(
        layer="L3",
        score=min(0.45, max(0.0, ratio * 0.4)),
        suggested_class="normal",
        parameters=(),
        evidence=(),
        details={
            "window_ready": True,
            "ae_loaded": True,
            "total_error": round(total_err, 4),
            "error_ratio": round(ratio, 3),
            "noise_ratio": round(noise_ratio, 3),
            "channel_errors": channel_dict,
        },
    )
