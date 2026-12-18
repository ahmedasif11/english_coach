# English Coach Flutter UI redesign brief

Voice-first English coach. Flutter lives in `mobile/`. Generated API client is `clients/dart/` (path dependency from `mobile/pubspec.yaml`). **Do not change API contracts, auth, or business logic.** Visual and layout only.

## The placement bug to fix first

Signed-in shell is `mobile/lib/widgets/console_scaffold.dart`: bottom nav **Today · Talk · You**.

Settings gear and **Log out** sit in the **top-right of the Today greeting** (`mobile/lib/screens/today_screen.dart`, `_TodayHeader`, only when `embedded: true`). That was added so logout could be tested from Today. It looks like chrome dumped in the header.

**Required placement:**
- Today: greeting + date + plan only. No settings icon. No logout.
- **You** tab (`progress_screen.dart`): keep Settings as a list row (already there: “Account and sign out”).
- **Settings** (`account_screen.dart`): keep **Sign out** there (and delete-account). That is the only logout control.
- Do not put Settings or Logout in the AppBar or in the bottom nav.
- Bottom nav stays three items: Today, Talk (centre, slightly emphasized), You.

Today also has an **Explore** chip row (Words, Scenarios, Timed talk, Week, History, Progress, Settings). That duplicates the You tab. Prefer: Today = today’s plan; You = hub for History / Words / Week / Settings. Do not scatter the same destinations everywhere.

## Screens to keep (same routes / same jobs)

| Screen | File | Job |
|---|---|---|
| Sign in | `screens/sign_in_screen.dart` | Email + password; Google button |
| Sign up | `screens/sign_up_screen.dart` | Email + password |
| Today | `screens/today_screen.dart` | Daily plan, accept/skip, start talk/practice |
| Talk | `screens/talk_screen.dart` | Live voice (dark “listening room” is fine) |
| You / Progress | `screens/progress_screen.dart` | Mastery + hub |
| Settings | `screens/account_screen.dart` | You + Learning, sign out, delete |
| Practice | `screens/practice_screen.dart` | Focused drill |
| Review | `screens/review_screen.dart` | Session analysis |
| History | `screens/history_screen.dart` | Past sessions |
| Words | `screens/words_screen.dart` | Lexicon |
| Week | `screens/week_screen.dart` | Weekly summary |
| Scenarios | `screens/scenarios_screen.dart` | Timed / scenario talk |
| Home | `screens/home_screen.dart` | Legacy; do not resurrect as a fourth tab |

HTML mockups (layout intent, not Tailwind-in-Flutter): `mobile/References/*.html`.

## Visual direction — must not look AI-generated

Avoid: Inter/Roboto everywhere, purple-to-blue gradients, glassmorphism, huge rounded cards with faint drop shadows, decorative empty-state illustrations, “Welcome back, [Name]! ✨”, icon-in-circle-on-pastel for every row, identical 16px padding on every screen, random emoji, overly symmetric dashboard grids.

Prefer a **quiet studio** that already exists in `lib/theme/tokens.dart`:
- Canvas `#FAF7F2`, surface white, hairline `#E6DFD3`, ink `#1E1B17`, muted `#6B6358`, accent teal `#107A6B`
- Talk: dark `#0E1420` with voice glow `#5FD3C4`
- Type: display ~30/600, body 16, labels 13; generous but not empty
- Radius 8–12, not 24+ capsules on everything
- One accent, used sparingly (primary actions, selected nav)
- Status colours always with icon + label (never colour-only)

Feel like a small language studio app someone designed by hand, not a GPT dashboard template.

## Constraints

- Keep widget `Key(...)`s used in tests (`settings-l1`, `settings-email`, etc.).
- Keep `AppState` / API client behaviour.
- Google Sign-In must still use the shared GIS instance (logout disconnects the same instance).
- `local-offline` / hosted profiles are backend concerns; UI just talks to the existing client.
