# OTMlar: how to earn ball at the top, 0-ball universities collapsed, place out of N

## What
- A "⚡ Universitetingizga ball yig'ing" card right under the university ranking (owner: ranking first). Each row opens the place that gives ball:
  - Kunlik 10 (+10 a right answer);
  - Avtotest (+5 a right answer);
  - passing the exam (+20, on the Avtotest screen);
  - fixing mistakes (+5);
  - creating a quiz (+20, 3 a day; opens Yaratish; the bot gives the ball, ADR 0014 in the bot repo);
  - inviting a friend (+50; opens the share sheet, or the university picker for users without a university).
  Today's ball / 300 meter is inside the card. The old chips and the separate Kunlik 10 button at the bottom are gone.
- Universities with 0 ball this week are no longer listed as "11, 11, 11…". The board shows only universities with ball. Below it, "Yana N ta universitet bu hafta hali ball yig'magan" expands to the rest, with "—" instead of a place.
- My university: "#3/11" and "3-o'rin · 11 ta OTM ichida" (N = universities on the board, i.e. with students). With 0 ball: "—" and "Bu hafta hali ball yo'q: birinchi ballni siz yig'ing!".
- Server (`GET /api/game/otm`): `board` = universities with ball (up to 50), then 0-ball ones (up to 60); `mine.rank` is null when the university has 0 ball.

## Why
The owner saw a board full of 0-ball universities at place 11, and users don't know how to earn ball. The info was at the bottom, below the whole board, and couldn't be tapped.

## How to test
`python3 -m pytest tests -q` (101 pass); `cd web && npx tsc --noEmit -p . && npm run build`. Open Reyting → OTMlar: tap each row of the card; tap "Yana N ta…" to expand.

## Rollback
Revert the commit. No migration.
