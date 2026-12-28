"""Unit tests verifying Phase 4 training, worker/trainer parity, and Isolation Forest."""

from pathlib import Path

import numpy as np

from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_station_by_id
from skyguard_ml.eval.isolation_forest import run_isolation_forest_baseline
from skyguard_ml.train.l3_autoencoder import train_conv1d_autoencoder
from skyguard_ml.train.l5_fusion import train_l5_fusion
from skyguard_worker.pipeline.l3_multivariate import load_autoencoder_json, reconstruct_window
from skyguard_worker.pipeline.l5_verdict import (
    L5_CLASSES,
    L5_FEATURE_NAMES,
    load_l5_model_json,
    predict_l5_model,
)


def test_l3_numpy_trainer_matches_worker_pure_python_inference(tmp_path: Path) -> None:
    rng = np.random.default_rng(7)
    t = np.linspace(0.0, 2.0 * np.pi, 24)
    base = np.stack(
        [30.0 + 4.0 * np.sin(t), 990.0 + 1.5 * np.cos(2 * t), 55.0 - 10.0 * np.sin(t)], axis=1
    )
    windows = np.stack([base + rng.normal(0.0, 0.25, size=base.shape) for _ in range(32)], axis=0)

    trained = train_conv1d_autoencoder(windows, epochs=4, batch_size=8, seed=7)
    out = tmp_path / "l3.json"
    trained.save_json(out)

    loaded = load_autoencoder_json(out)
    assert loaded is not None
    assert loaded.parameter_count() == 359

    sample_win = windows[0]
    norm_np = (sample_win - trained.means[None, :]) / trained.stds[None, :]
    recon_np = trained.forward(norm_np[None, :, :])[0]

    sample_tuples = [(float(r[0]), float(r[1]), float(r[2])) for r in sample_win]
    norm_py, recon_py = reconstruct_window(sample_tuples, loaded)

    max_diff = float(np.max(np.abs(np.asarray(recon_py) - recon_np)))
    assert max_diff < 1e-4, f"Parity mismatch between NumPy trainer and Python worker: {max_diff}"
    assert np.max(np.abs(np.asarray(norm_py) - norm_np)) < 1e-4


def test_l5_lightgbm_export_runs_in_pure_python_worker(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    n_feat = len(L5_FEATURE_NAMES)
    n_per_cls = 25
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    for cls_i in range(len(L5_CLASSES)):
        center = np.zeros(n_feat, dtype=np.float64)
        center[cls_i % n_feat] = 3.0
        xs.append(center[None, :] + rng.normal(0.0, 0.3, size=(n_per_cls, n_feat)))
        ys.append(np.full(n_per_cls, cls_i, dtype=np.int64))
    x_all = np.vstack(xs)
    y_all = np.concatenate(ys)
    perm = rng.permutation(len(x_all))
    x_all, y_all = x_all[perm], y_all[perm]

    split = int(0.7 * len(x_all))
    clf, iso, art = train_l5_fusion(
        x_all[:split], y_all[:split], x_all[split:], y_all[split:], seed=42
    )
    cal_probs = clf.predict_proba(x_all[split:])
    anomaly_cols = [
        idx
        for idx, class_id in enumerate(clf.classes_)
        if L5_CLASSES[int(class_id)] not in {"normal", "weather_event"}
    ]
    cal_anomaly_prob = iso.predict(cal_probs[:, anomaly_cols].sum(axis=1))
    anomaly_classes = [
        idx
        for idx, class_name in enumerate(L5_CLASSES)
        if class_name not in {"normal", "weather_event"}
    ]
    cal_is_anomaly = np.isin(y_all[split:], anomaly_classes)
    if np.count_nonzero(~cal_is_anomaly) >= 20:
        non_anomaly_scores = cal_anomaly_prob[~cal_is_anomaly]
        rank = min(
            len(non_anomaly_scores),
            int(np.ceil((len(non_anomaly_scores) + 1) * (1.0 - 1.0 / 168.0))),
        )
        expected_threshold = np.partition(non_anomaly_scores, rank - 1)[rank - 1]
    else:
        expected_threshold = 0.55
    assert np.isclose(art.conformal_threshold, expected_threshold)
    out = tmp_path / "l5.json"
    art.save_json(out)

    loaded = load_l5_model_json(out)
    assert loaded is not None
    pred_cls, conf, anom_p, prob_map = predict_l5_model(x_all[0].tolist(), loaded)
    assert pred_cls in (*L5_CLASSES, "uncertain")
    assert 0.0 <= conf <= 1.0
    assert 0.0 <= anom_p <= 1.0
    assert abs(sum(prob_map.values()) - 1.0) < 1e-5
    assert len(art.shap_importance) == len(L5_FEATURE_NAMES)


def test_isolation_forest_baseline_scores_clean_and_missing() -> None:
    stations = (get_station_by_id("IND-DEL-SAFD"),)
    df = simulate_network(
        start="2024-01-01T00:00:00Z",
        end="2024-01-20T23:00:00Z",
        stations=stations,
        seed=5,
        include_weather_events=False,
    )
    eval_df = df.copy()
    eval_df.loc[10, ["t_c", "p_hpa", "rh_pct"]] = np.nan
    preds = run_isolation_forest_baseline(df, eval_df, seed=5)
    assert len(preds) == len(eval_df)
    assert preds.loc[preds["ts"] == eval_df.loc[10, "ts"], "pred_class"].iloc[0] == "comm_gap"
