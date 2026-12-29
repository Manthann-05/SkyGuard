"""Export the trained L3 autoencoder to ONNX for browser and edge inference."""

import argparse
import json
from pathlib import Path
from typing import cast

import numpy as np
import onnx
from numpy.typing import NDArray
from onnx import TensorProto, helper, numpy_helper

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SOURCE = _REPO_ROOT / "ml" / "artifacts" / "l3_autoencoder.json"
_DESTINATION = _REPO_ROOT / "apps" / "web" / "public" / "models" / "l3_autoencoder.onnx"
_CHANNELS = 3


def _object(value: object, name: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"Expected {name} to be a JSON object.")
    return cast(dict[str, object], value)


def _array(value: object, shape: tuple[int, ...], name: str) -> NDArray[np.float32]:
    try:
        result = np.asarray(value, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric values for {name}.") from exc
    if result.shape != shape or not np.isfinite(result).all():
        raise ValueError(f"Expected finite {name} with shape {shape}, got {result.shape}.")
    return result


def _layer(
    artifact: dict[str, object],
    key: str,
    weight_shape: tuple[int, int, int],
    bias_shape: tuple[int],
) -> tuple[NDArray[np.float32], NDArray[np.float32]]:
    layer = _object(artifact.get(key), key)
    return (
        _array(layer.get("weight"), weight_shape, f"{key}.weight"),
        _array(layer.get("bias"), bias_shape, f"{key}.bias"),
    )


def _initializer(name: str, value: NDArray[np.float32]) -> onnx.TensorProto:
    return numpy_helper.from_array(value, name=name)


def export_l3_onnx(source: Path = _SOURCE, destination: Path = _DESTINATION) -> Path:
    """Export the current JSON-trained L3 weights and a compact metadata sidecar."""
    try:
        artifact = _object(json.loads(source.read_text(encoding="utf-8")), "model artifact")
    except OSError as exc:
        raise FileNotFoundError(f"L3 model artifact not found: {source}") from exc

    version = artifact.get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("L3 model artifact must include a non-empty version.")

    means = _array(artifact.get("means"), (_CHANNELS,), "means")
    stds = _array(artifact.get("stds"), (_CHANNELS,), "stds")
    if np.any(stds <= 0):
        raise ValueError("L3 standard deviations must be positive.")
    err_threshold = artifact.get("err_threshold")
    if not isinstance(err_threshold, (int, float)) or not np.isfinite(err_threshold):
        raise ValueError("L3 model artifact must include a finite error threshold.")
    channel_thresholds = _array(
        artifact.get("channel_thresholds"), (_CHANNELS,), "channel_thresholds"
    )
    if err_threshold <= 0 or np.any(channel_thresholds <= 0):
        raise ValueError("L3 error thresholds must be positive.")

    w1, b1 = _layer(artifact, "conv1", (8, 3, 3), (8,))
    w2, b2 = _layer(artifact, "conv2", (4, 8, 3), (4,))
    w3, b3 = _layer(artifact, "conv3", (8, 4, 3), (8,))
    w4, b4 = _layer(artifact, "conv4", (3, 8, 3), (3,))

    initializers = [
        _initializer("means", means.reshape(1, _CHANNELS, 1)),
        _initializer("stds", stds.reshape(1, _CHANNELS, 1)),
        _initializer("conv1.weight", w1),
        _initializer("conv1.bias", b1),
        _initializer("conv2.weight", w2),
        _initializer("conv2.bias", b2),
        _initializer("conv3.weight", w3),
        _initializer("conv3.bias", b3),
        _initializer("conv4.weight", w4),
        _initializer("conv4.bias", b4),
        _initializer("upsample.roi", np.asarray([], dtype=np.float32)),
        _initializer("upsample.scales", np.asarray([1.0, 1.0, 2.0], dtype=np.float32)),
    ]
    nodes = [
        helper.make_node("Transpose", ["raw_window"], ["channels_first"], perm=[0, 2, 1]),
        helper.make_node("Sub", ["channels_first", "means"], ["centered"]),
        helper.make_node("Div", ["centered", "stds"], ["normalized"]),
        helper.make_node(
            "Conv",
            ["normalized", "conv1.weight", "conv1.bias"],
            ["conv1"],
            pads=[1, 1],
            strides=[1],
        ),
        helper.make_node("Relu", ["conv1"], ["relu1"]),
        helper.make_node("MaxPool", ["relu1"], ["pool"], kernel_shape=[2], strides=[2]),
        helper.make_node(
            "Conv", ["pool", "conv2.weight", "conv2.bias"], ["conv2"], pads=[1, 1], strides=[1]
        ),
        helper.make_node("Relu", ["conv2"], ["relu2"]),
        helper.make_node(
            "Resize",
            ["relu2", "upsample.roi", "upsample.scales"],
            ["upsampled"],
            coordinate_transformation_mode="asymmetric",
            mode="nearest",
            nearest_mode="floor",
        ),
        helper.make_node(
            "Conv",
            ["upsampled", "conv3.weight", "conv3.bias"],
            ["conv3"],
            pads=[1, 1],
            strides=[1],
        ),
        helper.make_node("Relu", ["conv3"], ["relu3"]),
        helper.make_node(
            "Conv",
            ["relu3", "conv4.weight", "conv4.bias"],
            ["reconstructed_channels_first"],
            pads=[1, 1],
            strides=[1],
        ),
        helper.make_node(
            "Transpose", ["reconstructed_channels_first"], ["reconstruction"], perm=[0, 2, 1]
        ),
    ]
    graph = helper.make_graph(
        nodes,
        "SkyGuardL3Autoencoder",
        [helper.make_tensor_value_info("raw_window", TensorProto.FLOAT, ["batch", 24, _CHANNELS])],
        [
            helper.make_tensor_value_info(
                "reconstruction", TensorProto.FLOAT, ["batch", 24, _CHANNELS]
            )
        ],
        initializer=initializers,
    )
    model = helper.make_model(
        graph,
        producer_name="SkyGuard",
        producer_version="0.1.0",
        opset_imports=[helper.make_opsetid("", 17)],
    )
    model.ir_version = 10
    onnx.checker.check_model(model)

    destination.parent.mkdir(parents=True, exist_ok=True)
    onnx.save_model(model, destination)
    metadata = {
        "version": version,
        "means": means.tolist(),
        "stds": stds.tolist(),
        "err_threshold": float(err_threshold),
        "channel_thresholds": channel_thresholds.tolist(),
        "data_mode": "simulated",
        "input_shape": [24, _CHANNELS],
        "channel_order": ["t_c", "p_hpa", "rh_pct"],
    }
    destination.with_suffix(".metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=_SOURCE, help="Trained L3 JSON artifact.")
    parser.add_argument("--output", type=Path, default=_DESTINATION, help="Output ONNX file.")
    args = parser.parse_args()
    print(export_l3_onnx(args.source, args.output))


if __name__ == "__main__":
    main()
