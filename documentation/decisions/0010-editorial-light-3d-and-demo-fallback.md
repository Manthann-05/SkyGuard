# ADR 0005: Editorial Light 3D Design System & Seamless Synthetic Demo Fallback

- **Status:** Accepted
- **Date:** 2026-12-31

## Context
The frontend needed a cohesive, publication-grade light theme with bold architectural typography, real interactive 3D geometry across core workflows, and reliable demo resilience when the public backend is offline, cold-starting (Render Free sleep), or empty.

## Decisions
1. **"Alabaster & Signal" Light Theme (Zero Gradients):**
   - Replace cool grey `#E9EEF0` ground with warm alabaster paper (`#F6F5F0`) paired with crisp white surfaces (`#FFFFFF`), parchment muted panels (`#ECEBE4`), hairline rules (`#D4D2C7`), deep obsidian ink (`#111820`), cobalt signal (`#1D4ED8`), vermilion fault (`#C93326`), royal iris weather event (`#6D28D9`), and pine clear (`#157347`).
   - Retain all existing Tailwind token aliases (`chart`, `ink`, `isobar`, `warm-front`, `occluded`, `clear`) alongside new surface tokens (`surface`, `surface-muted`, `rule`, `muted`).
   - Strictly obey the CI-enforced zero-gradient, zero-glass-blur rule. Tactile 3D depth is achieved through crisp solid-offset borders, layered plinth shadows, and real WebGL geometry.
2. **Real 3D Rendering Throughout (React Three Fiber + Three.js):**
   - Centralize WebGL lifecycle inside `SceneViewport.tsx`: lazy-loaded client mounting, `IntersectionObserver` pause when off-screen, DPR capped at `2`, `prefers-reduced-motion` static framing, and error boundary / WebGL-loss architectural fallbacks.
   - Zero new npm dependencies added — reuses installed `three` and `@react-three/fiber`.
   - 3D scenes:
     - `StevensonScreen3D` (landing hero + exploded T/P/RH layers driven by scroll)
     - `SynopticField3D` (relief plane with Indian station towers, isobars, and witness lines)
     - `NetworkBeacon3D` (interactive station globe/cluster inside `/console`)
     - `SensorRig3D` (live T/P/RH telemetry rig inside `/stations/[stationId]` and `/replay`)
     - `HealthTowers3D` (network sensor health columns inside `/health`)
     - `SignalCore3D` (ONNX L3 reconstruction reactor inside `/lab`)
3. **Resilient Live-First + Explicitly Labelled Synthetic Demo Fallback:**
   - `useApiResource` attempts the live API with a 3.5 s timeout so cold-starting hosts never trap visitors in loading spinners or `"Failed to load"` screens.
   - When the API is unreachable, times out, or returns an empty collection on a fresh database, the UI seamlessly falls back to a deterministic Indian AWS demo dataset (`apps/web/src/lib/demoData.ts`) with a persistent, unambiguous **`Simulated demo data`** badge and a `"Retry live API"` action.
   - Every synthetic observation, alert, imputation, and health snapshot explicitly carries `simulated: true` (honoring `AGENTS.md` rule #3).
   - If the Fault Lab cannot load its ONNX model, show clearly labelled simulated scenario inputs only; never present a fabricated inference score or verdict.
4. **Night-shift mode retained:** Re-calibrated to deep slate ink (`#0E1621`) with high-contrast AA text and solid offset shadow tokens.
