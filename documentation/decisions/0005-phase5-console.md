# ADR 0005: Phase 5 Console, Station Detail, and Sensor Health

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Phase 5 adds the operational screens named in PRD §7: the forecaster console, station detail, and maintenance health queue. Phase 4 APIs supply observations, verdicts, alerts, sensor health, model state, and station metadata.

## Decisions

1. Build these screens from the existing REST and WebSocket contracts, importing DTOs from `@skyguard/contracts`; do not add a UI dependency or invent readings, health scores, or alert states.
2. Show explicit loading, request-failure, and no-data states. Label simulated records and evaluation data wherever they appear.
3. Use a responsive shared navigation shell and a user-selectable night-shift theme. Keep text and borders on the established ink/chart tokens; retain labeled status colors and the existing zero-gradient rule.
4. Draw station history with lightweight SVG rather than adding a charting package. Include a text summary so the trend is available without relying on the graphic.
5. Rank the health queue by the API-provided health score, lowest first. Do not infer sensor health from missing telemetry.
