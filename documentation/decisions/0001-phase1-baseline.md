# ADR 0001: Phase 1 Baseline Architecture & Schema Reconciliations

- **Status:** Accepted
- **Date:** 2026-12-26

## Context
During Phase 1 kickoff against `documentation/PRD.md` (SIH 2026 PS 26073), we identified host toolchain details and minor schema/contract ambiguities that should be resolved cleanly before building detection layers.

## Decisions
1. **Python 3.12 via `uv`:** The host has Python 3.14 (`py`) and a Windows Store stub for `python`, plus pre-installed CPython 3.12.14 under `uv`. Pin `>=3.12,<3.13` across `apps/api`, `apps/worker`, and `ml` for reliable prebuilt wheels across PyTorch, LightGBM, SHAP, and ONNX Runtime.
2. **Package management:** Use `pnpm` workspaces for JS/TS (`apps/web`, `packages/contracts`) and `uv` workspaces for Python (`apps/api`, `apps/worker`). Provide `scripts/dev.ps1` alongside `Makefile` for Windows PowerShell parity.
3. **Database schema reconciliations:**
   - Add `ingest_events` table to quarantine duplicate, out-of-order, and malformed ingest packets while keeping `observations` unique on `(station_id, ts)` and immutable.
   - Add `simulated: bool` to `observations` and `verdicts` (default `false`) so simulated readings are never mislabelled as live station data.
   - Add `pressure_type` (`station` | `sea_level`) to `observations` (in addition to station default) so mixed historical/live feeds are never conflated.
   - Store both numeric `severity_score` and categorical `severity_level` (`info` | `warning` | `critical`), plus `explanation` and `parameters` array directly on `verdicts` to match the API contract.
4. **Night-shift mode contrast:** Dark-mode surface/accent tokens will be finalized with WCAG AA contrast verification before implementing the night-shift toggle in Phase 5.
5. **Creative frontend reconciliation:** Maintain the strict zero-gradient, zero-glass-blur rule (CI enforced) while planning high-craft non-hijacked scroll-linked parallax, kinetic `Archivo` variable-width typography, cartographic SVG isobars, and lazy-loaded R3F 3D chapters for Phase 7.
6. **Edge/browser parity scope:** Three-way parity testing (Python / ONNX browser / ESP32 TFLite Micro) applies specifically to `L0 + L1 + L3`.
