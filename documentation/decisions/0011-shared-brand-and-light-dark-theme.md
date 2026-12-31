# ADR 0011: Shared Brand Mark and Light/Dark Theme

- **Status:** Accepted
- **Date:** 2026-12-31

## Context

The supplied SkyGuard shield should appear consistently across site navigation and browser identity.
The existing night palette was available only through the dashboard shell, and theme overrides
could turn `bg-ink` surfaces light while retaining white or dark chart-colored foreground text.

## Decisions

1. Use a cropped version of the supplied shield as the shared navigation mark and site icon; retain
   the accessible SkyGuard wordmark as text beside it.
2. Apply the system color preference by default. Keep the existing `skyguard-theme` storage key for
   an explicit light/day or dark/night selection, and expose the same toggle on the landing, replay,
   and dashboard headers.
3. Keep `bg-ink` dark in night mode and keep `text-chart` legible on dark surfaces. Express chart
   guide colors with theme tokens rather than fixed light-theme values.
