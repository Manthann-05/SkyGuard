"""Export the tracked L3 source weights to an int8 TFLite Micro model."""

import argparse
import hashlib
import importlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SOURCE = _REPO_ROOT / "ml" / "artifacts" / "l3_autoencoder.json"
_DESTINATION = _REPO_ROOT / "firmware" / "esp32" / "main" / "l3_autoencoder.tflite"
_INPUT_SHAPE = (1, 24, 3)
_CHANNELS = 3


def _read_artifact(source: Path) -> dict[str, Any]:
    try:
        value: object = json.loads(source.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FileNotFoundError(f"L3 model artifact not found: {source}") from exc
    if not isinstance(value, dict):
        raise ValueError("L3 source artifact must be a JSON object.")

    version = value.get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("L3 source artifact must include a non-empty version.")

    def array(name: str, shape: tuple[int, ...]) -> NDArray[np.float32]:
        try:
            result = np.asarray(value.get(name), dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric values for {name}.") from exc
        if result.shape != shape or not np.isfinite(result).all():
            raise ValueError(f"Expected finite {name} with shape {shape}, got {result.shape}.")
        return result

    means = array("means", (_CHANNELS,))
    stds = array("stds", (_CHANNELS,))
    if np.any(stds <= 0):
        raise ValueError("L3 source standard deviations must be positive.")
    channel_thresholds = array("channel_thresholds", (_CHANNELS,))
    err_threshold = value.get("err_threshold")
    if not isinstance(err_threshold, (int, float)) or not np.isfinite(err_threshold):
        raise ValueError("L3 source must include a finite error threshold.")
    if err_threshold <= 0 or np.any(channel_thresholds <= 0):
        raise ValueError("L3 source error thresholds must be positive.")

    layers: dict[str, tuple[NDArray[np.float32], NDArray[np.float32], int, int]] = {}
    for key, in_channels, out_channels in (
        ("conv1", 3, 8),
        ("conv2", 8, 4),
        ("conv3", 4, 8),
        ("conv4", 8, 3),
    ):
        layer = value.get(key)
        if not isinstance(layer, dict):
            raise ValueError(f"Missing L3 source layer {key}.")
        try:
            weight = np.asarray(layer.get("weight"), dtype=np.float32)
            bias = np.asarray(layer.get("bias"), dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric values for {key}.") from exc
        if weight.shape != (out_channels, in_channels, 3) or not np.isfinite(weight).all():
            raise ValueError(f"Invalid {key}.weight shape or non-finite values.")
        if bias.shape != (out_channels,) or not np.isfinite(bias).all():
            raise ValueError(f"Invalid {key}.bias shape or non-finite values.")
        layers[key] = (weight, bias, in_channels, out_channels)

    return {
        "version": version,
        "means": means,
        "stds": stds,
        "err_threshold": float(err_threshold),
        "channel_thresholds": channel_thresholds,
        "layers": layers,
    }


def _representative_dataset(
    stds: NDArray[np.float32], seed: int = 2026073
) -> Iterator[list[NDArray[np.float32]]]:
    rng = np.random.default_rng(seed)
    hours = np.arange(24, dtype=np.float32)
    for index in range(128):
        if index % 2 == 0:
            window = rng.normal(0.0, 1.25, size=_INPUT_SHAPE).astype(np.float32)
            yield [window]
            continue
        phase = rng.uniform(-np.pi, np.pi)
        daily_cycle = 2 * np.pi * (hours - 8) / 24 + phase
        pressure_cycle = 2 * np.pi * hours / 12 + phase
        window = np.column_stack(
            (
                rng.uniform(0.15, 0.35) * np.sin(daily_cycle),
                rng.uniform(0.015, 0.035) * np.sin(pressure_cycle),
                rng.uniform(0.12, 0.3) * np.cos(daily_cycle),
            )
        ).astype(np.float32)
        window += rng.normal(0.0, (0.015, 0.002, 0.02), size=(24, 3)).astype(np.float32)
        window += rng.normal(0.0, 0.1, size=(1, 3)).astype(np.float32)
        scenario = index % 5
        if scenario == 1:
            window[23, 0] += 12.0 / stds[0]
        elif scenario == 2:
            window[18:, 1] += 20.0 / stds[1]
        elif scenario == 3:
            window[12:, 2] = window[11, 2]
        elif scenario == 4:
            window[16:, 0] += 3.0 / stds[0]
        yield [window.reshape(_INPUT_SHAPE)]


def _build_float_model(artifact: dict[str, Any]) -> Any:
    try:
        tf = importlib.import_module("tensorflow")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "TensorFlow is required for int8 export. Install with "
            "`uv sync --package skyguard-ml --extra tflite-export`."
        ) from exc

    inputs = tf.keras.Input(shape=(24, 3), batch_size=1, dtype=tf.float32, name="normalized_window")
    layers = tf.keras.layers
    conv1 = layers.Conv1D(8, 3, padding="same", activation="relu", name="conv1")
    conv2 = layers.Conv1D(4, 3, padding="same", activation="relu", name="conv2")
    conv3 = layers.Conv1D(8, 3, padding="same", activation="relu", name="conv3")
    conv4 = layers.Conv1D(3, 3, padding="same", name="conv4")
    values = conv1(inputs)
    values = layers.MaxPooling1D(pool_size=2, strides=2, name="max_pool")(values)
    values = conv2(values)
    values = layers.UpSampling1D(size=2, name="upsample")(values)
    values = conv3(values)
    outputs = conv4(values)
    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="skyguard_l3_autoencoder")

    for layer_name, layer in (
        ("conv1", conv1),
        ("conv2", conv2),
        ("conv3", conv3),
        ("conv4", conv4),
    ):
        weights, bias, _in_channels, _out_channels = artifact["layers"][layer_name]
        layer.set_weights([np.transpose(weights, (2, 1, 0)), bias])
    return model


def export_l3_tflite(source: Path = _SOURCE, destination: Path = _DESTINATION) -> Path:
    """Create a fully integer-quantized TFLite graph and metadata sidecar."""
    artifact = _read_artifact(source)
    model = _build_float_model(artifact)
    tf = importlib.import_module("tensorflow")
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = lambda: _representative_dataset(artifact["stds"])
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    model_bytes = cast(bytes, converter.convert())

    interpreter = tf.lite.Interpreter(model_content=model_bytes, num_threads=1)
    interpreter.allocate_tensors()
    inputs = interpreter.get_input_details()
    outputs = interpreter.get_output_details()
    if len(inputs) != 1 or len(outputs) != 1:
        raise ValueError("The converted L3 model must have exactly one input and output.")
    input_detail = inputs[0]
    output_detail = outputs[0]
    if (
        tuple(input_detail["shape"]) != _INPUT_SHAPE
        or tuple(output_detail["shape"]) != _INPUT_SHAPE
        or input_detail["dtype"] is not np.int8
        or output_detail["dtype"] is not np.int8
    ):
        raise ValueError("The converted L3 model must use int8 tensors shaped [1, 24, 3].")
    input_scale, input_zero_point = input_detail["quantization"]
    output_scale, output_zero_point = output_detail["quantization"]
    if min(input_scale, output_scale) <= 0:
        raise ValueError("The converted L3 model has invalid input/output quantization scales.")

    max_bytes = 100 * 1024
    if len(model_bytes) > max_bytes:
        raise ValueError(
            f"Quantized L3 model is {len(model_bytes)} bytes; target is at most {max_bytes}."
        )

    source_bytes = source.read_bytes()
    metadata = {
        "version": artifact["version"],
        "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "data_mode": "simulated",
        "input_domain": "normalized",
        "input_shape": list(_INPUT_SHAPE),
        "channel_order": ["t_c", "p_hpa", "rh_pct"],
        "means": artifact["means"].tolist(),
        "stds": artifact["stds"].tolist(),
        "err_threshold": artifact["err_threshold"],
        "channel_thresholds": artifact["channel_thresholds"].tolist(),
        "input_scale": float(input_scale),
        "input_zero_point": int(input_zero_point),
        "output_scale": float(output_scale),
        "output_zero_point": int(output_zero_point),
        "quantization": "int8_full_integer",
        "model_size_bytes": len(model_bytes),
        "calibration": "seeded simulated diurnal profiles, Fault Lab scenarios, and stress windows",
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(model_bytes)
    destination.with_suffix(".metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=_SOURCE, help="Tracked L3 JSON artifact.")
    parser.add_argument("--output", type=Path, default=_DESTINATION, help="TFLite output path.")
    args = parser.parse_args()
    output = export_l3_tflite(args.source, args.output)
    print(output)


if __name__ == "__main__":
    main()
