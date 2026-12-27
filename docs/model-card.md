# SkyGuard — Model Card

> Metrics below are strictly from reproducible `scripts/dev.ps1 eval` / `make eval` runs (`data_mode="simulated"`). No targets are claimed as achieved results.

## Identity
- **Problem Statement:** SIH 2026 #26073 (MoES / IMD)
- **Measured Inputs:** Temperature (`t_c`, °C), Atmospheric Pressure (`p_hpa`, hPa), Relative Humidity (`rh_pct`, %)
- **Context Inputs:** Latitude, Longitude, Elevation (`elevation_m`), UTC timestamp
- **Cascade Planned:** L0 Ingest -> L1 Physics -> L2 Temporal -> L3 Multivariate -> L4 Spatial -> L5 Verdict

## Measured Baseline — `threshold_baseline_v1` (Phase 2)
- **Data mode:** `simulated` (seed `2026073`, 30 Indian reference stations across coast/plains/desert/hills, hourly 2023–2024, simulated analogs of real-event windows)
- **Evaluated on:** Future year `2024` (24 train stations = `test_temporal_2024`, 6 held-out stations = `test_spatial_held_out_2024`)
- **Command:** `uv run --package skyguard-ml python -m skyguard_ml.eval.runner`

| Split | Precision | Recall | Event-F1 | TP / FP / FN | Clean FA/stn-wk | Weather-event FA/stn-wk | ECE (10 bins) |
| --- | ---: | ---: | ---: | :---: | ---: | ---: | ---: |
| `test_temporal_2024` | 0.228 | 0.824 | 0.357 | 117 / 397 / 25 | 0.228 | 9.333 | 0.114 |
| `test_spatial_held_out_2024` | 0.303 | 0.833 | 0.444 | 30 / 69 / 6 | 0.230 | 0.000 | 0.117 |

### Per-class event recall (`test_temporal_2024`)
| Fault class | Detected / Support | Event recall |
| --- | :---: | ---: |
| `comm_gap` | 24 / 24 | 100.00% |
| `corrupt` | 26 / 26 | 100.00% |
| `frozen` | 27 / 27 | 100.00% |
| `spike` | 30 / 36 | 83.33% |
| `noise_burst` | 10 / 12 | 83.33% |
| `drift` | 0 / 7 | 0.00% |
| `step_bias` | 0 / 10 | 0.00% |

### Known baseline failure modes (motivating Phases 3–4)
1. **Zero recall on `step_bias` (including +3.0 °C Mungeshpur-style case) and `drift`** in the temporal split — naive range/step rules cannot see sub-threshold offsets without temporal harmonics and spatial neighbours.
2. **Severe weather-event false alarms (9.333 FA/stn-wk)** — naive persistence (`frozen_run_len=4`) flags prolonged RH saturation near 100% during monsoon onset as a frozen sensor.
3. **Low precision (0.228)** — single-station threshold rules over-fire without multivariate or spatial corroboration.
