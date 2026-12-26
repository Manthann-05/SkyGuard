# SkyGuard ML Workspace

Phase 2–4 home for:
- `data/` — NOAA ISD & Open-Meteo downloaders and station manifests
- `inject/` — Seeded fault generator (`spike`, `frozen`, `drift`, `step_bias`, `noise_burst`, communication)
- `train/` — Harmonic baseline, LightGBM lag/verdict models, 1D convolutional autoencoder
- `eval/` — Event-level F1, false-alarm suite, baselines, and ablations
- `export/` — ONNX and int8 TFLite Micro exporters
