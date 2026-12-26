# ML & Pipeline Rules (SkyGuard)

- **Six-layer cascade:** L0 (Ingest) -> L1 (Physics) -> L2 (Temporal) -> L3 (Multivariate) -> L4 (Spatial) -> L5 (Verdict).
- **Verdict classes:** `normal`, `weather_event`, `spike`, `frozen`, `drift`, `step_bias`, `noise_burst`, `comm_gap`, `corrupt`, `uncertain`.
- **Measured inputs:** Only `t_c` (°C), `p_hpa` (hPa), `rh_pct` (%). Context: `lat`, `lon`, `elevation_m`, timestamp.
- **Domain rules:**
  - Dew point formula must guard `0 < rh_pct <= 100` before `ln(rh_pct / 100)`.
  - Include 12 h harmonic in L2 to model tropical atmospheric pressure tide.
  - Monsoon RH saturation near 100% is not automatically `frozen`; check T and P movement.
  - Record `pressure_type` (`station` vs `sea_level`) per observation; never mix them.
  - Allow `uncertain` with lower confidence when spatial neighbours are offline.
- **Honest evaluation:** Never fabricate metrics. Split by time (future year) and held-out stations. Always include the real-event false-alarm suite (Biparjoy, Michaung, Remal, May 2024 heatwave, monsoon onsets).
- **Parity scope:** 3-way parity (Python, ONNX browser, ESP32 TFLite Micro) covers `L0 + L1 + L3`.
