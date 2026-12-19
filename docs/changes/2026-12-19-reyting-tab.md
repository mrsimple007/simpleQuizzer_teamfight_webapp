# Reyting tab in the mini app

## What
- A fifth bottom tab, **🏆 Reyting** (`#/rating`, `#/rating/otm|players|uni`), between Yaratish and Premium.
- Hero with the week range and a live countdown to Monday 00:00 Tashkent (updates every 30 s).
- Three tiles: my place among players, my university's place, today's ball out of 300. The first two open their segment.
- A sticky segment bar:
  - **🏛 OTMlar**: the university board (my university, ball meter, Kunlik 10, ways to earn, podium, list, rules, picker).
  - **👥 O'yinchilar**: this week's players by correct answers: a podium for the top three, then the list with gaps, and the player card. If I'm not on the board, a "get on the board" button.
  - **🎓 OTMim**: my university's card, place, score, my place inside it and the student list; if no university is chosen, the picker.
- With phase 2 off, only the players board is shown (no segments, one tile).
- Profile: the weekly board moved out; a row links to Reyting instead.
- Old links keep working: `#/otm` and `?s=otm` (the bot's `/reyting` button) open the OTMlar segment; `#/otm/<id>` still opens one university. `?s=rating` opens the tab.

## Why
The owner asked for one tab that shows all the rankings. Before, the player board sat at the bottom of Profile and the OTM board was a separate screen.

## How
- `web/src/screens/Rating.tsx` (new). `screens/Otm.tsx` now exports `OtmPanel`, `PickCta`, `UniPicker`, `StudentList` and `weekRange`; the full-screen OTM page is gone.
- Router: `{ name: "rating", tab? }`; the "otm" route is removed. Segment changes use `history.replaceState`, so they don't add history entries or scroll to the top.
- No backend change: the tab uses the existing `/api/leaderboard`, `/api/game/otm` and `/api/game/otm/{id}`. The same privacy rules apply (first names only; no user ids reach the page).
- CSS: `.rt-*`; the tab bar uses 5 columns.

## How to test
1. `cd web && npx tsc --noEmit -p . && npm run build`; `python3 -m pytest tests -q` (64 pass).
2. In Telegram, open the bot's `/reyting` → the Reyting tab opens on OTMlar.
3. Switch segments, scroll (the bar stays on top), open a player's card, and open a university.
4. Use an account with no university → OTMim shows the picker.
5. Set `GAME_PHASE2=0` on the mini app service → only the players board shows.

## Rollback
Revert the commit. No data or migration is involved.

## Screenshots (sample data)
![OTMlar](img/rating/1_rating_otm.jpg) ![O'yinchilar](img/rating/3_players.jpg) ![OTMim](img/rating/6_my_uni.jpg) ![No university](img/rating/9_uni_none.jpg) ![Phase 2 off](img/rating/10_phase1_only.jpg)
