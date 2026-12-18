# UI redesign notes

Visual and layout only. No API, auth, `AppState` or route changes.

## Where things live now
- **Today**: date + greeting + today's plan. No gear, no Log out, no Explore row.
- **Talk**: unchanged job. Scenarios and Timed talk are reached from its launch screen.
- **You**: 30-day figures, History / Words / Week, grouped mastery, recent days, and
  **Settings** as the last row.
- **Settings**: Sign out and Delete account live here only.

## Design language
- Serif (system Georgia / serif fallback, no bundled fonts) for headings and anything
  read closely; sans for UI. `AppTheme.serif()`.
- Lists are ruled (`RuledRow`, `NavRow`) instead of stacked bordered cards.
- Status = icon + label (`InlineStatus`); colour only reinforces.
- Talk is the one solid mark in the bottom bar.
- Shared `ConsolePanel` / `SectionLabel` / `StatusChip` / `StateView` were restyled so
  Review and Practice pick up the look without logic changes.

## Tests changed
`english_coach_app_logout_test.dart`: the old tests tapped `Log out` and a `Settings`
tooltip on Today. They now assert Today has neither, check the three-item nav, and
sign out via You > Settings > Sign out. All widget `Key`s are unchanged.
