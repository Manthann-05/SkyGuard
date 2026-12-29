# SkyGuard ML Workspace

Phase 2–4 home for:
- `data/` — NOAA ISD & Open-Meteo downloaders and station manifests
- `inject/` — Seeded fault generator (`spike`, `frozen`, `drift`, `step_bias`, `noise_burst`, communication)
- `train/` — Harmonic baseline, LightGBM lag/verdict models, 1D convolutional autoencoder
- `eval/` — Event-level F1, false-alarm suite, baselines, and ablations
- `onnx_export.py` — validate and export the trained L3 JSON artifact for browser inference

The small L3 source weights and thresholds are tracked at
`artifacts/l3_autoencoder.json` so the export is reproducible from a clean clone.
Export them into the web app's public model assets with:

```powershell
uv run --package skyguard-ml python -m skyguard_ml.onnx_export
```

The export writes the ONNX graph and a metadata sidecar under
`apps/web/public/models/`. The source model and evaluation data are simulated;
the browser demo labels them accordingly.
