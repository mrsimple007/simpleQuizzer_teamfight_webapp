# Mini app: playful, chunky redesign

Before and after: `2026-12-19-warm-redesign.jpg`, in this folder.

## What
- **Style** (`web/src/styles.css`, rewritten):
  - A dark slate base, with bright colour tiles: blue, green, honey, coral and slate.
  - Every card, button, option and tile has a visible 2px border and a darker 3D bottom
    edge, and it sinks when tapped.
  - Nunito (rounded and bold, Latin and Cyrillic) replaces Onest; JetBrains Mono is kept only
    for code samples.
  - Icons are thicker and sit on soft coloured blobs (`.badge` in blue, green, coral, purple
    or slate).
  - Honey (`--accent #ffb938`) stays the brand colour for the main buttons and the active tab.
- **Home** (Library):
  - The avatar has an online dot, with a greeting by time of day, the name and a coin balance.
  - Colour tiles:
    - Avtotest: wide and blue, with a "Bepul" tag.
    - Fayldan quiz: green.
    - Guruh testi: slate.
    - Mavzu bo'yicha and Xatolar: small tiles; Xatolar shows a count badge.
  - The library list is underneath, with pill tabs.
- **Avtotest**: a blue hero card with a white button; passed tickets are solid green and failed
  ones solid coral.
- **Player**: chunky options; right and wrong answers are filled green or coral, with a
  matching explanation card.
- **Result**: the score ring is green at 85% and up, honey at 60% and up, coral below that,
  with an encouraging line.
- **Telegram**: the header and background colours (`tg.ts`) follow `--bg`.
- **Text**: new i18n keys in uz, ru and en: `hiMorning`, `hiDay`, `hiEvening`, `hiNight`,
  `hiSub`, `free`, `resGreat`, `resGood`, `resLow`, `rightShort`, `avtShort`, `tileFileSub`,
  `tileGroupSub`. Also a `greeting()` helper.

No API or behaviour changes and no new dependencies. The only new navigation is the home tiles,
which open screens that already existed.

## Why
Users found the app "dry". The reference was a warm, cute, chunky style with colour tiles and
rounded icons.

## How to test
1. `cd web && npm run build`. TypeScript and the build should pass.
2. Open the mini app from the bot and check:
   - Each home tile opens the right screen: Avtotest, Fayldan quiz, Guruh testi, Mavzu
     bo'yicha and Xatolar.
   - "Continue" and the library list work.
   - Answer and finish a test: the colours and the ring.
   - Avtotest: the ticket colours.
   - Russian, and a wide screen (the sidebar from 900 px).
3. With reduced motion on, nothing should animate.

## Rollback
Revert the commit and rebuild `app_dist`. Only the frontend changes.
