"""Pure-NumPy 1D Convolutional Autoencoder trainer for L3 (24 h x 3 channels).

Matches ``skyguard_worker.pipeline.l3_multivariate`` layer-for-layer:
  Conv1D(3->8, k=3, pad=1, ReLU) -> MaxPool1D(2)
  -> Conv1D(8->4, k=3, pad=1, ReLU) -> Upsample1D(2)
  -> Conv1D(4->8, k=3, pad=1, ReLU) -> Conv1D(8->3, k=3, pad=1, linear)
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

F64 = NDArray[np.float64]


def _conv1d_fwd(x: F64, w: F64, b: F64) -> F64:
    """x: (N, T, Cin), w: (Cout, Cin, 3), b: (Cout,) -> (N, T, Cout)."""
    n_s, t_len, _c_in = x.shape
    c_out = w.shape[0]
    x_pad = np.pad(x, ((0, 0), (1, 1), (0, 0)), mode="constant")
    out = np.zeros((n_s, t_len, c_out), dtype=np.float64)
    for k in range(3):
        out += np.einsum("ntc,oc->nto", x_pad[:, k : k + t_len, :], w[:, :, k])
    out += b[None, None, :]
    return out


def _conv1d_bwd(d_out: F64, x: F64, w: F64) -> tuple[F64, F64, F64]:
    """Exact analytic gradients (d_x, d_w, d_b) for Conv1D(k=3, pad=1)."""
    t_len = x.shape[1]
    x_pad = np.pad(x, ((0, 0), (1, 1), (0, 0)), mode="constant")
    d_x_pad = np.zeros_like(x_pad)
    d_w = np.zeros_like(w)
    d_b = d_out.sum(axis=(0, 1))
    for k in range(3):
        d_w[:, :, k] = np.einsum("nto,ntc->oc", d_out, x_pad[:, k : k + t_len, :])
        d_x_pad[:, k : k + t_len, :] += np.einsum("nto,oc->ntc", d_out, w[:, :, k])
    return d_x_pad[:, 1:-1, :], d_w, d_b


def _maxpool2_fwd(x: F64) -> tuple[F64, NDArray[np.bool_]]:
    """x: (N, T, C) with even T -> (N, T/2, C) + mask of argmax positions."""
    even = x[:, 0::2, :]
    odd = x[:, 1::2, :]
    choose_even = even >= odd
    out = np.where(choose_even, even, odd)
    return out, choose_even


def _maxpool2_bwd(d_out: F64, choose_even: NDArray[np.bool_]) -> F64:
    n_s, t_half, ch = d_out.shape
    d_x = np.zeros((n_s, t_half * 2, ch), dtype=np.float64)
    d_x[:, 0::2, :] = np.where(choose_even, d_out, 0.0)
    d_x[:, 1::2, :] = np.where(choose_even, 0.0, d_out)
    return d_x


def _upsample2_fwd(x: F64) -> F64:
    return np.repeat(x, 2, axis=1)


def _upsample2_bwd(d_out: F64) -> F64:
    return d_out[:, 0::2, :] + d_out[:, 1::2, :]


@dataclass(slots=True)
class TrainedAutoencoder:
    means: F64
    stds: F64
    params: dict[str, F64]
    err_threshold: float
    channel_thresholds: tuple[float, float, float]
    final_train_mse: float
    version: str = "l3-conv1d-ae-v1"

    def forward(self, norm_x: F64) -> F64:
        p = self.params
        h1 = np.maximum(0.0, _conv1d_fwd(norm_x, p["w1"], p["b1"]))
        p1, _m1 = _maxpool2_fwd(h1)
        h2 = np.maximum(0.0, _conv1d_fwd(p1, p["w2"], p["b2"]))
        u1 = _upsample2_fwd(h2)
        h3 = np.maximum(0.0, _conv1d_fwd(u1, p["w3"], p["b3"]))
        return _conv1d_fwd(h3, p["w4"], p["b4"])

    def window_errors(self, raw_windows: F64) -> tuple[F64, F64]:
        """Return (total_err [N], per_channel_err [N, 3]) matching worker weighting."""
        norm_x = (raw_windows - self.means[None, None, :]) / self.stds[None, None, :]
        recon = self.forward(norm_x)
        sq = (norm_x - recon) ** 2
        full_mse = sq.mean(axis=1)
        tail_mse = sq[:, -6:, :].mean(axis=1)
        ch_err = 0.4 * full_mse + 0.6 * tail_mse
        return ch_err.mean(axis=1), ch_err

    def to_json_dict(self) -> dict[str, Any]:
        p = self.params
        return {
            "version": self.version,
            "means": [round(float(v), 6) for v in self.means],
            "stds": [round(float(v), 6) for v in self.stds],
            "conv1": {"weight": p["w1"].tolist(), "bias": p["b1"].tolist()},
            "conv2": {"weight": p["w2"].tolist(), "bias": p["b2"].tolist()},
            "conv3": {"weight": p["w3"].tolist(), "bias": p["b3"].tolist()},
            "conv4": {"weight": p["w4"].tolist(), "bias": p["b4"].tolist()},
            "err_threshold": round(float(self.err_threshold), 6),
            "channel_thresholds": [round(float(v), 6) for v in self.channel_thresholds],
            "final_train_mse": round(float(self.final_train_mse), 6),
        }

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json_dict()) + "\n", encoding="utf-8")


def _he_init(rng: np.random.Generator, c_out: int, c_in: int, k: int = 3) -> F64:
    scale = float(np.sqrt(2.0 / (c_in * k)))
    return rng.normal(0.0, scale, size=(c_out, c_in, k)).astype(np.float64)


def train_conv1d_autoencoder(
    windows: F64,
    *,
    epochs: int = 12,
    batch_size: int = 128,
    lr: float = 0.008,
    seed: int = 2026073,
    threshold_quantile: float = 0.99,
) -> TrainedAutoencoder:
    """Train the compact 1D Conv Autoencoder on clean (N, 24, 3) windows using Adam."""
    if windows.ndim != 3 or windows.shape[1] != 24 or windows.shape[2] != 3:
        raise ValueError(f"Expected windows shape (N, 24, 3), got {windows.shape}")
    if len(windows) < 16:
        raise ValueError("Need at least 16 clean windows to train L3 autoencoder.")

    rng = np.random.default_rng(seed)
    means = windows.mean(axis=(0, 1))
    stds = np.maximum(windows.std(axis=(0, 1)), 1e-3)
    norm_all = (windows - means[None, None, :]) / stds[None, None, :]

    params: dict[str, F64] = {
        "w1": _he_init(rng, 8, 3, 3),
        "b1": np.zeros(8, dtype=np.float64),
        "w2": _he_init(rng, 4, 8, 3),
        "b2": np.zeros(4, dtype=np.float64),
        "w3": _he_init(rng, 8, 4, 3),
        "b3": np.zeros(8, dtype=np.float64),
        "w4": _he_init(rng, 3, 8, 3),
        "b4": np.zeros(3, dtype=np.float64),
    }
    m: dict[str, F64] = {k: np.zeros_like(v) for k, v in params.items()}
    v: dict[str, F64] = {k: np.zeros_like(v) for k, v in params.items()}
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    step = 0
    n_samples = len(norm_all)
    final_mse = 0.0

    for _epoch in range(epochs):
        perm = rng.permutation(n_samples)
        epoch_loss = 0.0
        n_batches = 0
        for start in range(0, n_samples, batch_size):
            xb = norm_all[perm[start : start + batch_size]]
            if len(xb) < 4:
                continue

            # Forward pass with saved activations
            z1 = _conv1d_fwd(xb, params["w1"], params["b1"])
            h1 = np.maximum(0.0, z1)
            p1, mask1 = _maxpool2_fwd(h1)
            z2 = _conv1d_fwd(p1, params["w2"], params["b2"])
            h2 = np.maximum(0.0, z2)
            u1 = _upsample2_fwd(h2)
            z3 = _conv1d_fwd(u1, params["w3"], params["b3"])
            h3 = np.maximum(0.0, z3)
            out = _conv1d_fwd(h3, params["w4"], params["b4"])

            diff = out - xb
            loss = float(np.mean(diff * diff))
            epoch_loss += loss
            n_batches += 1

            # Backward pass
            d_out = (2.0 / diff.size) * diff
            d_h3, dw4, db4 = _conv1d_bwd(d_out, h3, params["w4"])
            d_z3 = d_h3 * (z3 > 0.0)
            d_u1, dw3, db3 = _conv1d_bwd(d_z3, u1, params["w3"])
            d_h2 = _upsample2_bwd(d_u1)
            d_z2 = d_h2 * (z2 > 0.0)
            d_p1, dw2, db2 = _conv1d_bwd(d_z2, p1, params["w2"])
            d_h1 = _maxpool2_bwd(d_p1, mask1)
            d_z1 = d_h1 * (z1 > 0.0)
            _d_x, dw1, db1 = _conv1d_bwd(d_z1, xb, params["w1"])

            grads = {
                "w1": dw1,
                "b1": db1,
                "w2": dw2,
                "b2": db2,
                "w3": dw3,
                "b3": db3,
                "w4": dw4,
                "b4": db4,
            }
            step += 1
            for key, g in grads.items():
                g_clip = np.clip(g, -5.0, 5.0)
                m[key] = beta1 * m[key] + (1.0 - beta1) * g_clip
                v[key] = beta2 * v[key] + (1.0 - beta2) * (g_clip * g_clip)
                m_hat = m[key] / (1.0 - beta1**step)
                v_hat = v[key] / (1.0 - beta2**step)
                params[key] -= lr * m_hat / (np.sqrt(v_hat) + eps)

        final_mse = epoch_loss / max(n_batches, 1)

    ae = TrainedAutoencoder(
        means=means,
        stds=stds,
        params=params,
        err_threshold=1.0,
        channel_thresholds=(1.0, 1.0, 1.0),
        final_train_mse=final_mse,
    )
    tot_err, ch_err = ae.window_errors(windows)
    # Apply modest safety multiplier over training 99th quantile to curb false alarms
    ae.err_threshold = max(float(np.quantile(tot_err, threshold_quantile)) * 1.8, 0.35)
    ae.channel_thresholds = (
        max(float(np.quantile(ch_err[:, 0], threshold_quantile)) * 2.0, 0.45),
        max(float(np.quantile(ch_err[:, 1], threshold_quantile)) * 2.0, 0.45),
        max(float(np.quantile(ch_err[:, 2], threshold_quantile)) * 2.0, 0.45),
    )
    return ae
