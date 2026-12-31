# ADR 0007: Phase 7 Landing, Motion, and Observation Replay

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

Phase 7 turns the existing static landing page into the editorial entry point described in PRD
§6–§7 and adds a replay route. It needs an interactive 3D station view, but the web workspace had
no 3D renderer. The existing station-series endpoint provides chronological observations and
verdicts suitable for an evidence-preserving replay.

## Decisions

1. Use the user-approved `three` and `@react-three/fiber` dependencies for a small schematic globe.
   Render markers only for coordinates returned by the existing stations API; do not imply that
   marker color or placement describes sensor health or weather.
2. Load WebGL only on the client and provide a coordinate-based SVG fallback for loading, missing
   WebGL, and unavailable station data. Cap device pixel ratio at 2 and stop the render loop when
   the scene is off-screen or reduced motion is requested.
3. Keep scroll choreography native and non-hijacking: progressively enhance with CSS scroll
   timelines, leave normal document scrolling intact, and disable decorative movement for
   `prefers-reduced-motion`.
4. Build `/replay` only from the selected station's API `SeriesPoint[]`, in timestamp order. Do not
   synthesize readings or verdicts; preserve raw values and show imputed values separately. Playback
   starts only after the user presses Play, and each point retains its API `simulated` label.
5. Add no remote imagery, new backend endpoint, or third-party map service.
