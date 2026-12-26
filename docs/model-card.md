# SkyGuard — Model Card

> Placeholder created in Phase 1. Metrics will be populated strictly from reproducible `make eval` runs in Phases 2–4. No targets may be claimed as measured results.

- **Problem Statement:** SIH 2026 #26073 (MoES / IMD)
- **Measured Inputs:** Temperature (°C), Atmospheric Pressure (hPa), Relative Humidity (%)
- **Context Inputs:** Latitude, Longitude, Elevation (m), UTC timestamp
- **Cascade:** L0 Ingest -> L1 Physics -> L2 Temporal -> L3 Multivariate -> L4 Spatial -> L5 Verdict
