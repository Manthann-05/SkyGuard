# SkyGuard agent rules

- Source of truth: `documentation/PRD.md`. Plan before coding. One phase at a time.
- Never use gradients in UI, especially on buttons (`linear-gradient`, `radial-gradient`, `conic-gradient`, `bg-gradient` are banned and fail CI).
- Never fabricate data or metrics. Label simulated data explicitly in UI and API payloads.
- Raw observations are immutable. Store imputations beside raw values, never overwrite them.
- Run lint, type check, gradient check, and tests before saying a task is done.
- Record design decisions in `documentation/decisions/`.
- Ask before adding a new service or major dependency.
- Use Conventional Commits and keep history clean on `main`.
- Detailed domain rules live in `.agents/rules/frontend.md`, `.agents/rules/backend.md`, and `.agents/rules/ml.md`.
