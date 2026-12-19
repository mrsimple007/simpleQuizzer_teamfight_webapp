# ⚔️ Duels from more places (mini app)

## What
- **Result screen**: a coral "⚔️ Do'stni duelga chaqir" button ("17/20 topdingiz. Kim kuchliroq?") above Qaytadan / Ulashish / Guruhga ulashish.
- **Library**: each quiz row has a ⚔️ button next to it.
- **Reyting → O'yinchilar** and **Profile**: a "Do'stni duelga chaqir" card that opens the duel picker.
- **Duel picker** `#/duel` (and `?s=duel`, used by the bot's 20:00 reminders and /kunlik): the "Guruh testi" list, but in duel mode.
- Every duel follows the same flow (`web/src/duel.ts`): open a room (`POST /api/battle`, as before) → Telegram's share sheet with the invite (`t.me/<bot>?start=join_battle_<room>_<quiz>` plus "I got X/Y on <quiz>. Can you beat me?") → the sender enters the room.

## Why
The owner wants duels in more places to promote the bot. Each invite is a bot deep link, so the friend lands in the bot and is signed up. If the room has expired by then, the bot offers the quiz solo and "challenge back" (bot repo, `src/duel.py`).

## How
- New: `web/src/duel.ts` (`startDuel`, `duelText`, `joinLink`), `web/src/DuelCard.tsx`.
- Router: `{ name: "battle", duel?: true }` ↔ `#/duel`. `BattlePick` takes `duel`.
- `Result` now gets `me` (for the battle page's token sign-in, as in `BattlePick`).
- i18n: `duel*` keys (uz/ru/en). CSS: `.duel-cta`, `.lib-duo`, `.duel-mini`.
- No backend change. `/api/battle` returns 503 when `MAX_ROOMS` is reached; the app then says the rooms are busy.

## How to test
1. `cd web && npx tsc --noEmit -p . && npm run build`; `python3 -m pytest tests -q` (64 pass).
2. In Telegram: finish a quiz in the app → ⚔️ → the share sheet opens with the score text → after sending, the app goes to the room. The friend's link opens the bot → join.
3. Tap ⚔️ on a Library row, and the cards in Reyting and Profile → the duel picker opens → pick a quiz → same flow.

## Risks
- More rooms in memory. Each tap opens one; rooms expire after 1 hour, and the limit is `MAX_ROOMS`.
- The share sheet and the room page open almost together (600 ms apart). On some desktop clients the share opens in a new window; the room still loads.

## Rollback
Revert the commit (the bot's fallback keeps working with the old app).

## Screenshots (sample data)
![Result](img/duel/1_result.jpg) ![Library](img/duel/2_library_rows.jpg) ![Duel picker](img/duel/3_duel_pick.jpg) ![Reyting](img/duel/4_rating_duel.jpg) ![Profile](img/duel/5_profile_duel.jpg)
