# Players board: university under each name, "+N" for the last 3 hours, +1 ball per right answer

## What
- `GET /api/leaderboard` rows carry `uni` (the player's university short name, only when picked; one query for the board's players, cached 5 min) and `recent` instead of `today`.
- `recent` = right answers added in about the last 3 hours. `activity_days` has days only, so the server keeps a snapshot of the board ({user: week's right answers}) every 10 minutes in memory (one uvicorn worker) and compares with the oldest snapshot of the same week within ~3 hours. Chips appear once the oldest snapshot is an hour old, so after a deploy they come back within an hour. Players who were not on the board in that snapshot get no chip.
- The chip says just "+N" (hint: "So'nggi 3 soatda +N to'g'ri javob"). On Monday it no longer equals the week total.
- Every right answer in any quiz gives +1 ball to the player's university, 100 a day (`answer_later`, kind `ans`; bot repo ADR 0015). The OTMlar ball card has a row for it (opens the library).

## Why
Owner, 2026-12-21: show the player's university, make "+N" mean recent climbing, and let right answers count for the university.

## How to test
`python3 -m pytest tests -q` (103 pass); `cd web && npx tsc --noEmit -p . && npm run build`. Open Reyting → O'yinchilar: universities under names; "+N" chips an hour after deploy.

## Rollback
Revert the commit (no migration).
