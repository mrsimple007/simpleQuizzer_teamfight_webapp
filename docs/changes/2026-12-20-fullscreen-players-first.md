# Full screen on phones, Players first, OTM numbers (2026-12-20)

## What

- **Full screen.** On iOS and Android with Telegram 8.0+, the app calls `requestFullscreen()` at start, in both the React app (`tg.ts`) and the battle page (`index.html`). Older clients and desktop stay expanded as before.
  - `--safe-t` (Telegram's `--tg-safe-area-inset-top` + `--tg-content-safe-area-inset-top`) keeps the page, the sticky Reyting bar, toasts and the university picker below the status bar and Telegram's floating buttons. A solid strip covers that area while scrolling. It is 0 px when not full screen.
- **Reyting opens on O'yinchilar,** now the first segment. "OTMim" is renamed "Mening OTM"; on phones the icon shows only on the selected segment, so the labels fit. The links that are about universities (the "fight for your university" banner, the Kunlik 10 result, Profile, `#/otm`) still open OTMlar.
- **University numbers.** The board showed 0 ball and 0 students for every university. Fixed in the bot repo: `migrations/2026-12-22_otm_account_age.sql`.

## Why

The owner asked for the app to open at full size and for the Reyting tab to start with players. The OTM numbers were 0 because the 3-day new-account rule was measured from the game profile, which everyone got on 19 Dec.

## How to test

- On a phone with a current Telegram, open the app. There should be no Telegram header, and nothing should sit under the close and menu buttons. Scroll the Reyting tab: the sticky bar should stay below the buttons.
- On Telegram Desktop or an old client, nothing changes.
- Open Reyting from the tab bar: O'yinchilar is selected.

## Rollback

Revert the commit. The full-screen call is only one function, `fullscreenOnPhones()` in `tg.ts`, plus one line in `index.html`.
