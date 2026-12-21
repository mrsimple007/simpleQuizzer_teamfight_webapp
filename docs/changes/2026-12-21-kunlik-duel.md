# Kunlik 10 duel, university picker link, room card frame fix

## What
- **Kunlik 10 duel** (`web/src/screens/Daily.tsx` `Rival`, `.kd*` in `styles.css`, i18n `kd*`):
  after finishing, the result screen shows me vs today's rival (friend or random), won/lost/draw,
  "🎲 Boshqa raqib" (random only) and "⚔️ Do'stni shu 10 savolga chaqirish" (share sheet with
  `t.me/<bot>?start=kd_<id>`).
- `game2_api.py`:
  - `GET /api/game/daily/rival`: only after the user played today; first name, university short
    and score only (no ids); `{"rival": null}` when none or the migration is not run.
  - `POST /api/game/daily/challenge`: returns the start argument, counts a share.
  - `GET /api/game/daily`: a challenged friend gets the inviter's language set before their first answer.
  - `POST /api/game/daily/answer`: on the last answer, tells the inviter who won (once, via the bot).
- **`?s=otmpick`** (`App.tsx`, `router.ts`, `Rating.tsx`, `Otm.tsx`): opens OTMlar with the
  university picker open (the bot's "pick your university" button).
- **Room page frame fix** (`index.html`): the solo card's class `solo` clashed with `body.solo`,
  so its border was drawn around the whole page and the question went off the frame. Renamed to `solo-box`.

## Why
Owner's requests of 2026-12-21; the bot repo's ADR 0017.

## Needs
Bot repo `migrations/2026-12-29_kunlik_duel_and_uni_nudge.sql`.

## How to test
- `python3 -m pytest tests -q` (122 pass); `cd web && npx tsc --noEmit -p . && npm run build`.
- Screenshots with sample data: random won, friend lost, nobody yet.
- Manual: finish Kunlik 10; share the challenge; open as a second account; finish; first account gets the result.
- Room page: play a duel alone on a phone: the question card stays inside the screen.

## Rollback
Revert the commit (app_dist included).
