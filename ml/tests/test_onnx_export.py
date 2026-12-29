import json
from pathlib import Path

import numpy as np
import onnx
import pytest
from onnx.reference import ReferenceEvaluator

from skyguard_ml.onnx_export import export_l3_onnx
from skyguard_ml.train.l3_autoencoder import TrainedAutoencoder

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MODEL_PATH = _REPO_ROOT / "ml" / "artifacts" / "l3_autoencoder.json"


def _trained_model(artifact: dict[str, object]) -> TrainedAutoencoder:
    params: dict[str, np.ndarray] = {}
    for source_name, target_name in (
        ("conv1", "w1"),
        ("conv2", "w2"),
        ("conv3", "w3"),
        ("conv4", "w4"),
    ):
        layer = artifact[source_name]
        assert isinstance(layer, dict)
        params[target_name] = np.asarray(layer["weight"], dtype=np.float64)
        params[target_name.replace("w", "b")] = np.asarray(layer["bias"], dtype=np.float64)

    thresholds = artifact["channel_thresholds"]
    assert isinstance(thresholds, list)
    return TrainedAutoencoder(
        means=np.asarray(artifact["means"], dtype=np.float64),
        stds=np.asarray(artifact["stds"], dtype=np.float64),
        params=params,
        err_threshold=float(artifact["err_threshold"]),
        channel_thresholds=tuple(float(value) for value in thresholds),  # type: ignore[arg-type]
        final_train_mse=0.0,
        version=str(artifact["version"]),
    )


def test_exported_onnx_matches_numpy_autoencoder(tmp_path: Path) -> None:
    output = export_l3_onnx(_MODEL_PATH, tmp_path / "l3_autoencoder.onnx")
    model = onnx.load(output)
    onnx.checker.check_model(model)

    raw_windows = (
        np.random.default_rng(42)
        .normal(
            loc=np.asarray([24.0, 954.0, 60.0]),
            scale=np.asarray([5.0, 15.0, 10.0]),
            size=(2, 24, 3),
        )
        .astype(np.float32)
    )
    artifact = json.loads(_MODEL_PATH.read_text(encoding="utf-8"))
    trained = _trained_model(artifact)
    expected = trained.forward(
        (raw_windows.astype(np.float64) - trained.means[None, None, :])
        / trained.stds[None, None, :]
    ).astype(np.float32)
    actual = ReferenceEvaluator(model).run(None, {"raw_window": raw_windows})[0]

    np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-5)
    assert actual.shape == (2, 24, 3)
    metadata = json.loads(output.with_suffix(".metadata.json").read_text(encoding="utf-8"))
    assert metadata["data_mode"] == "simulated"
    assert metadata["channel_order"] == ["t_c", "p_hpa", "rh_pct"]


def test_export_rejects_malformed_layer_weights(tmp_path: Path) -> None:
    artifact = json.loads(_MODEL_PATH.read_text(encoding="utf-8"))
    artifact["conv1"]["weight"] = [[[1.0]]]
    source = tmp_path / "invalid_model.json"
    source.write_text(json.dumps(artifact), encoding="utf-8")

    with pytest.raises(ValueError, match="conv1.weight"):
        export_l3_onnx(source, tmp_path / "invalid.onnx")


def test_export_reports_missing_source_artifact(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="L3 model artifact not found"):
        export_l3_onnx(tmp_path / "missing.json", tmp_path / "missing.onnx")
