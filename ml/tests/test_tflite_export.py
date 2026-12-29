import hashlib
import json
from pathlib import Path
from typing import cast

import numpy as np
import pytest

from skyguard_ml.tflite_export import export_l3_tflite
from skyguard_ml.train.l3_autoencoder import TrainedAutoencoder

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SOURCE = _REPO_ROOT / "ml" / "artifacts" / "l3_autoencoder.json"


def _trained_model() -> TrainedAutoencoder:
    artifact = json.loads(_SOURCE.read_text(encoding="utf-8"))
    params: dict[str, np.ndarray] = {}
    for index, key in enumerate(("conv1", "conv2", "conv3", "conv4"), start=1):
        params[f"w{index}"] = np.asarray(artifact[key]["weight"], dtype=np.float64)
        params[f"b{index}"] = np.asarray(artifact[key]["bias"], dtype=np.float64)
    return TrainedAutoencoder(
        means=np.asarray(artifact["means"], dtype=np.float64),
        stds=np.asarray(artifact["stds"], dtype=np.float64),
        params=params,
        err_threshold=float(artifact["err_threshold"]),
        channel_thresholds=(
            float(artifact["channel_thresholds"][0]),
            float(artifact["channel_thresholds"][1]),
            float(artifact["channel_thresholds"][2]),
        ),
        final_train_mse=float(artifact["final_train_mse"]),
        version=str(artifact["version"]),
    )


def _fault_lab_windows() -> np.ndarray:
    artifact = json.loads(_SOURCE.read_text(encoding="utf-8"))
    stds = np.asarray(artifact["stds"], dtype=np.float32)
    rows = np.asarray(
        [
            [
                0.25 * np.sin((2 * np.pi * (hour - 8)) / 24),
                0.025 * np.sin((2 * np.pi * hour) / 12),
                0.2 * np.cos((2 * np.pi * (hour - 8)) / 24),
            ]
            for hour in range(24)
        ],
        dtype=np.float32,
    )
    windows = [rows.copy()]
    temperature_spike = rows.copy()
    temperature_spike[23, 0] += 12.0 / stds[0]
    windows.append(temperature_spike)
    pressure_step = rows.copy()
    pressure_step[18:, 1] += 20.0 / stds[1]
    windows.append(pressure_step)
    humidity_frozen = rows.copy()
    humidity_frozen[12:, 2] = rows[11, 2]
    windows.append(humidity_frozen)
    temperature_bias = rows.copy()
    temperature_bias[16:, 0] += 3.0 / stds[0]
    windows.append(temperature_bias)
    return np.stack(windows)


def _verdict_flags(
    window: np.ndarray, reconstruction: np.ndarray, metadata: dict[str, object]
) -> tuple[tuple[bool, ...], bool]:
    errors = []
    for channel in range(3):
        diff = window[:, channel] - reconstruction[:, channel]
        full_mse = float(np.mean(diff**2))
        tail_mse = float(np.mean(diff[-6:] ** 2))
        errors.append(0.4 * full_mse + 0.6 * tail_mse)
    channel_thresholds = np.asarray(cast(list[float], metadata["channel_thresholds"]))
    total_threshold = cast(float, metadata["err_threshold"])
    flags = tuple(bool(flag) for flag in np.asarray(errors) > channel_thresholds)
    return flags, bool(float(np.mean(errors)) > total_threshold)


def test_export_rejects_missing_source(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="L3 model artifact not found"):
        export_l3_tflite(tmp_path / "missing.json", tmp_path / "missing.tflite")


def test_int8_tflite_matches_numpy_l3_within_quantization_tolerance(tmp_path: Path) -> None:
    tf = pytest.importorskip("tensorflow")
    output_path = export_l3_tflite(_SOURCE, tmp_path / "l3_autoencoder.tflite")
    metadata = json.loads(output_path.with_suffix(".metadata.json").read_text(encoding="utf-8"))
    tracked_model = _REPO_ROOT / "firmware" / "esp32" / "main" / "l3_autoencoder.tflite"
    tracked_metadata = json.loads(
        tracked_model.with_suffix(".metadata.json").read_text(encoding="utf-8")
    )
    assert output_path.read_bytes() == tracked_model.read_bytes()
    assert tracked_metadata["source_sha256"] == hashlib.sha256(_SOURCE.read_bytes()).hexdigest()
    assert metadata["quantization"] == "int8_full_integer"
    assert metadata["data_mode"] == "simulated"
    assert metadata["input_domain"] == "normalized"
    assert metadata["channel_order"] == ["t_c", "p_hpa", "rh_pct"]
    assert metadata["model_size_bytes"] <= 100 * 1024

    interpreter = tf.lite.Interpreter(model_path=str(output_path), num_threads=1)
    interpreter.allocate_tensors()
    input_detail = interpreter.get_input_details()[0]
    output_detail = interpreter.get_output_details()[0]
    assert input_detail["dtype"] is np.int8
    assert output_detail["dtype"] is np.int8
    assert input_detail["shape"].tolist() == [1, 24, 3]
    assert output_detail["shape"].tolist() == [1, 24, 3]
    operators = {
        operation["op_name"]
        for operation in interpreter._get_ops_details()
        if operation["op_name"] != "DELEGATE"
    }
    assert operators == {"CONV_2D", "MAX_POOL_2D", "RESHAPE", "TILE"}

    windows = np.concatenate(
        (
            np.random.default_rng(42).normal(0.0, 1.25, size=(8, 24, 3)),
            _fault_lab_windows(),
        )
    )
    expected = _trained_model().forward(windows.astype(np.float64))
    actual_windows: list[np.ndarray] = []
    actual_flags = []
    expected_flags = []
    for index, window in enumerate(windows):
        normalized = window.astype(np.float32)[None, ...]
        quantized = np.clip(
            np.round(normalized / metadata["input_scale"] + metadata["input_zero_point"]),
            -128,
            127,
        ).astype(np.int8)
        interpreter.set_tensor(input_detail["index"], quantized)
        interpreter.invoke()
        quantized_output = interpreter.get_tensor(output_detail["index"]).astype(np.float32)
        actual = (
            quantized_output - metadata["output_zero_point"]
        ) * metadata["output_scale"]
        actual_windows.append(actual[0])
        actual_flags.append(_verdict_flags(normalized[0], actual[0], metadata))
        expected_flags.append(_verdict_flags(normalized[0], expected[index], metadata))

    np.testing.assert_allclose(np.asarray(actual_windows), expected, atol=0.12, rtol=0.05)
    assert actual_flags == expected_flags
