# Frontend Rules (SkyGuard)

- **ZERO gradients** anywhere in UI code or CSS: `linear-gradient`, `radial-gradient`, `conic-gradient`, and `bg-gradient` are strictly forbidden and fail CI.
- **No glass blur, no neon-on-black, no purple glow, no identical card grids, no fade-up spam.**
- **Color tokens** (always paired with a text label or symbol):
  - `chart`: `#E9EEF0` (light background)
  - `ink`: `#0E2233` (text, borders; night-shift bg)
  - `isobar`: `#1F5AA6` (data lines, primary button)
  - `warm-front`: `#C8372D` (sensor fault)
  - `occluded`: `#6B3FA0` (genuine weather event)
  - `clear`: `#1E7F63` (healthy)
- **Typography:** `Archivo` variable font (`wdth` axis) for display headings; `IBM Plex Sans` for UI and tabular numerals (`font-variant-numeric: tabular-nums`).
- **Buttons:** Solid fill, 2px `ink` border, 6px radius, 3px solid offset shadow that collapses on press, visible focus ring, minimum 44px touch target.
- **Creative motion (Phase 7):** Non-hijacked scroll-linked parallax, differential scroll speeds, kinetic `Archivo` width axis tied to pressure/scroll, flat cartographic SVG isobars, and R3F 3D chapters (lazy-loaded, DPR capped at 2, paused off-screen, instanced geometry). Respect `prefers-reduced-motion`.
- **Types:** TypeScript strict, zero `any`. Import API DTOs from `@skyguard/contracts` (generated from OpenAPI).
- **Accessibility:** WCAG 2.2 AA, keyboard complete, charts include text summaries, simulated data always labelled `"Simulated"`.
