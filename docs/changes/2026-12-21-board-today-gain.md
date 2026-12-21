# Players board: "+N bugun" (right answers added today)

## What
- `GET /api/leaderboard` rows carry `today`: right answers the player added today (Tashkent day), only when above 0, never above their week total. Read from `activity_days_simplequiz` (today's rows of the board's players, one query, cached 60 s). No ids leave the server.
- Podium: a green "+N bugun" chip next to ▲▼ under the name. List rows: the chip under the score. uz/ru/en ("+N bugun", "+N сегодня", "+N today").

## Why
The owner wants to see who is climbing since the last rating update, like the ▲▼ chips. ▲▼ compare with yesterday's ranks and are hidden on Mondays (the week starts over); "+N bugun" works every day. On a Monday it equals the week total.

## How to test
`python3 -m pytest tests -q` (98 pass); `cd web && npx tsc --noEmit -p . && npm run build`; open Reyting → O'yinchilar after answering a few Kunlik 10 / quiz questions today.

## Rollback
Revert the commit (no migration). If the table read fails, the board shows without the chips.
