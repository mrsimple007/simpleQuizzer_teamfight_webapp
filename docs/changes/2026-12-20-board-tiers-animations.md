# Leaderboard: level tiers, animations, ▲▼ moves (2026-12-20)

## What

- **Level tiers.** These appear on every avatar: the board, the podium, OTM students, the player card and the home level bar. Code: `tierOf()` in `game.tsx`.

  | Level | Tier (uz / ru / en) | Look |
  |---|---|---|
  | 1–2 | Yangi / Новичок / Rookie | stone ring, grey badge |
  | 3–4 | Bronza / Бронза / Bronze | bronze |
  | 5–9 | Kumush / Серебро / Silver | silver |
  | 10–19 | Oltin / Золото / Gold | gold, the badge shines |
  | 20–29 | Olmos / Алмаз / Diamond | rotating diamond ring |
  | 30+ | Afsona / Легенда / Legend | flame ring that glows |

  A frame bought with ⭐ still replaces the ring. The level badge always shows the tier. The player card shows "5-daraja · Kumush".

- **Podium.** The steps rise in the order 3 → 2 → 1. The avatars drop in with a small overshoot, and the scores count up. #1 gets a bobbing 👑, slow rays behind it and a light sweep across the gold step every 6 s.
- **List.** Rows come in one by one after the podium, 40 ms apart, and the scores count up. My row glows twice.
- **▲▼ since yesterday.** The chip under the rank shows ▲2, ▼1 or YANGI (not on the board yesterday). There are no chips on Monday, because the week starts over.
  - Server: `game_api.board_moves()` calls `game_board_moves(ids)` and caches yesterday's ranks for the day. The app gets only `move` and `new`, never ids.
- **Names with no letter** (".", "...") show "O'yinchi" and 👤 instead of a dot.
- **Motion rules.** Only transform and opacity are animated. With "reduce motion" on, the loops stop and the numbers show at once.

## Needs

Bot repo `migrations/2026-12-22_board_moves.sql`, a read-only function with no tables. Until it is run there are no arrows; everything else works.

## How to test

- `python3 -m pytest tests -q`: `tests/test_board_moves.py` covers up, down and new, the daily cache, Monday, a missing function, and that no ids are sent.
- `cd web && npx tsc --noEmit -p . && npm run build`
- Open Reyting → O'yinchilar and watch the steps rise and the numbers count. Then turn on "reduce motion" in the OS settings: there are no loops and the final numbers show at once.

![podium](img/2026-12-20-board-podium.png)
![rows](img/2026-12-20-board-rows.png)

## Rollback

Revert the commit. To remove the function, run `DROP FUNCTION public.game_board_moves(bigint[]);`.
