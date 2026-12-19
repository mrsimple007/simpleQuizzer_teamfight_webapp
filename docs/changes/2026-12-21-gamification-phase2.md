# Gamification phase 2, mini app side (2026-12-21)

The full description, database, rollout and rollback are in the bot repo: `docs/changes/2026-12-21-gamification-phase2.md` and ADR 0010. On by default (no variables needed); `GAME_ENABLED=0` or `GAME_PHASE2=0` turns it off.

## What
**Backend**
- `game.py`: phase 2 numbers (`BALL_TOTAL_CAP` 300, Kunlik 10 10/right, Avtotest 5 with a 50/100 cap, exam 20, fixed mistake 5 with a cap of 50, the 1.5 s rule, `WEEK_PLAN`), `avt_cap()`, `daily_public()` (questions without answers).
- `game_api.py`: `phase2()`, a 5-minute Premium cache for the Avtotest cap; ball from Avtotest answers, passed exams and fixed mistakes; the game state also returns `phase2`, `ball_today`, `ball_cap`, `university_id`, `remind_off`. `player_card` and `pick_row` are shared with the university page.
- `game2_api.py` (new), all 404 unless phase 2 is on:
  - `GET /api/game/universities`, `POST /api/game/university {id}` (409 within 30 days);
  - `GET /api/game/otm` (board cached 60 s, top 50), `GET /api/game/otm/{id}` (top 20 students, first names only), `GET /api/game/otm/{id}/player/{pos}?name=` (409 if the list moved, 403 if hidden);
  - `GET /api/game/daily` (no answers until answered), `POST /api/game/daily/answer`, `POST /api/game/daily/report` (only after answering);
  - `POST /api/game/remind {off}`.
- `profile_api.py`: `/api/premium` returns `week` while phase 2 is on.
- The user id always comes from verified initData; user ids never leave the backend.

**Screens** (`web/src`)
- `screens/Otm.tsx`: the 🏛 rating (podium, list, my university, today's ball, ways to earn), the picker (search, grouped by kind) and a university's page with player cards.
- `screens/Daily.tsx`: Kunlik 10 in the player's look, "+10 ball", "⚠️ Xato savol", summary.
- Home: a Kunlik 10 tile and a 🏛 banner. Profile: today's ball in the level card and a 🔔 reminders switch. Premium: the 1-week row.
- Routes `#/otm`, `#/otm/<id>`, `#/daily`; start params `s=daily`, `s=otm` (used by the bot's reminder buttons).
- Texts in uz, ru and en (English says "points").

Screenshots (sample data): `2026-12-21-gamification-otm.png`, `2026-12-21-gamification-daily.png`.

## How to test
- `python3 -m pytest tests -q` (64, including `tests/test_game2.py`).
- `cd web && npx tsc --noEmit -p . && npm run build`.

## Rollback
Set `GAME_PHASE2=0` (or `GAME_ENABLED=0` for the whole game), or revert the commit. Nothing in phase 1 depends on it.
