# ADR 0004: Phase 4 Intelligence — L3 Autoencoder, L4 Spatial, L5 Fusion, Health & Imputation

- **Status:** Accepted
- **Date:** 2026-12-28

## Context
Phase 4 completes the six-layer detection cascade (L3–L5), TreeSHAP explainability, CUSUM-based sensor health scoring, uncertainty-weighted imputation, the Isolation Forest comparison baseline (deferred from Phase 2), and full layer ablations evaluated honestly against PRD §3 targets.

## Decisions
1. **ML dependencies (`ml/pyproject.toml`):**
   - Add `scikit-learn`, `lightgbm`, and `shap` (all explicitly approved in PRD §8) for training, isotonic calibration, split conformal thresholding, TreeSHAP attributions, and the Isolation Forest baseline.
   - Defer `torch` and `onnxruntime` to Phase 6 if needed, to avoid multi-GB downloads and keep Phase 4 training deterministic and fast on CPU.
2. **Compact 1D Convolutional Autoencoder for L3 (pure NumPy train, pure Python runtime):**
   - Input window: 24 hourly samples × 3 channels (`[T, P, RH]`), standardized per-station/global stats.
   - Architecture: `Conv1D(3→8, k=3, pad=1, ReLU) → MaxPool1D(2) → Conv1D(8→4, k=3, pad=1, ReLU) → Upsample(2) → Conv1D(4→8, k=3, pad=1, ReLU) → Conv1D(8→3, k=3, pad=1, linear)`.
   - Total parameters: ~360 weights (~1.4 KB float32, well under the 100 KB ESP32 budget).
   - Trained with analytic backpropagation + Adam in NumPy in `ml/`; exported as JSON weights read by pure-Python forward pass in `apps/worker` (zero heavy runtime dependency in the worker container, easily ported to JS/WebWorker in Phase 6 and TFLite Micro / C++ in Phase 8).
3. **L4 Spatial Neighbour Consistency:**
   - Distance- and elevation-aware weighting using Haversine distance (`exp(-d / 200 km)`), comparing residuals from each station's own baseline (never raw elevation-biased values!).
   - Uses robust median and `1.4826 * MAD` across available neighbours.
   - When 0 neighbours are online, lowers confidence and emits `uncertain` on ambiguous L2/L3 anomalies rather than forcing a fault verdict.
4. **L5 Verdict Fusion (LightGBM + Isotonic + Split Conformal + TreeSHAP):**
   - Trained strictly on 2023 train-station windows with an internal time-ordered calibration split for isotonic regression (`P(anomaly)`) and split conformal prediction (nominal per-reading `alpha = 1/168`; serial correlation means this is not a weekly false-alarm guarantee).
   - Runtime worker evaluates exported LightGBM `dump_model()` JSON trees with a pure-Python tree walker (`exact` floating-point match, zero C/OpenMP runtime requirement in Docker) and falls back cleanly to deterministic L0–L4 fusion if model artifacts are absent.
   - Do not run L5 until L3 has a complete 24-hour window; before then, use deterministic L0–L4 fusion so unavailable zero-filled features cannot force a cold-start fault verdict. Preserve L3's thresholded noise-burst finding rather than allowing L5 to suppress it.
   - Offline evaluation computes exact `shap.TreeExplainer` attributions and saves feature importances + per-verdict SHAP explanations.
5. **Sensor Health & CUSUM Drift:**
   - Daily health score (0–100) per `(station_id, parameter)` combining recent fault rate, mean absolute residual bias, and noise inflation ratio.
   - Two-sided tabular CUSUM (`k = 0.5 σ`, `h = 5.0 σ`) on neighbour-adjusted (or temporal) residuals detects slow drift.
   - Days-to-out-of-tolerance `[low, high]` is computed **only** when the linear trend slope is statistically clear (`n >= 48`, `|t_stat| >= 2.5`) and trending toward the tolerance limit.
6. **Uncertainty-Weighted Imputation:**
   - Inverse-variance blend of temporal harmonic prediction and spatial neighbour residual-adjusted estimate, returning `(value, low, high, method)` for a 90% interval (`±1.6449 σ`).
   - Imputations are stored exclusively in `imputations`; raw `observations` remain immutable.
