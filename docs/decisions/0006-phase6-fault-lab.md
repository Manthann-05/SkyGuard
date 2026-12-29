# ADR 0006: Phase 6 Fault Lab and Browser ONNX Inference

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

Phase 6 delivers an interactive Fault Lab and browser inference using the trained L3 convolutional autoencoder. Phase 4 intentionally kept model training NumPy-only and stored weights in JSON; no ONNX exporter or browser runtime existed.

## Decisions

1. Use the existing Phase 4 L3 JSON weights as the sole model source. Export a checked ONNX graph with `onnx` and run it in-browser through `onnxruntime-web`; do not retrain or substitute model weights in this phase.
2. The browser demo generates explicitly simulated 24-hour windows and fault cases locally. It shows L3 reconstruction error against the model's exported thresholds, not a fabricated live verdict or a replacement for the complete L0–L5 pipeline.
3. Keep the existing 24-hour, three-channel `[t_c, p_hpa, rh_pct]` input contract. Export the normalization and reconstruction graph; calculate the same weighted full-window/tail error in the browser.
4. Preserve an explicit simulated-data disclosure in model metadata and the Fault Lab. No new backend service is required.
5. Copy the runtime's WASM loader and binary into generated public assets during web dev/build. Include those assets and the model files in the standalone Docker runtime.
