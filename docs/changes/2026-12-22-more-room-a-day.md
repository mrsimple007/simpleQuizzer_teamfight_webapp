# More room a day (2026-12-22)

## What
- `game.py`: `ANS_BALL_CAP` 200 (was 100), `XP_ANSWER_CAP` 400 (was 200), `CREATE_CAP` 5 (was 3), `BALL_TOTAL_CAP` 500 (was 300).
- i18n (uz, ru, en):
  - "Kuniga eng ko'pi 500 ball";
  - "Istalgan quiz (kuniga 200 gacha)";
  - "Quiz yaratish (kuniga 5 ta)";
  - "Bugungi 10 ta chaqiruv tugadi".
- Rating ball card fallback: 500.
- The database limits are in the bot repo's `migrations/2027-01-04_more_room_a_day.sql` (ADR 0022 there).

## Why
- Owner, 2026-12-22: the limits were too strict, and students solved quizzes without getting points.

## How to test
- `python3 -m pytest tests -q`: 173 pass; the expected caps are updated.
- `cd web && npx tsc --noEmit -p . && npm run build`.
- After the migration: the OTM ball card shows "/ 500", and the 4th to 10th university duels of a day are accepted.

## Rollback
- Revert the commit; the database migration has its own rollback.
