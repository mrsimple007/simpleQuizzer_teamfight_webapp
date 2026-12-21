# OTMlar: "Sertifikatgacha" line

## What
- `GET /api/game/otm` returns `cert` for users with a university: `{ball, top_gap, team_place, team_min}`:
  - `ball`: the user's ball this month;
  - `top_gap`: ball still needed to pass the month's 3rd student (0 when in the top 3);
  - `team_place`: their university's place when it is in the top 3, else null;
  - `team_min`: 300.
  Read from the bot repo's `cert_month_cut` (cached 5 minutes) and `cert_my_month` (one user). `null` before the bot's `migrations/2026-12-24_certificates.sql` is run, or if either call fails.
- The OTMlar hero card shows a 🎖 "Sertifikatgacha" block under the month's leaders: the personal line ("Shaxsiy sertifikat (top 3) uchun yana N ball" / "Siz oyning eng yaxshi 3 o'quvchisi qatoridasiz!"), the team line with a progress bar up to 300, and "Sertifikatlar har oyning 1-sanasida bot orqali yuboriladi". uz/ru/en.

## Why
The bot now sends monthly certificates (bot `docs/changes/2026-12-21-certificates.md`, ADR 0013). The line shows students how close they are.

## How to test
`python3 -m pytest tests -q` (100 pass); `cd web && npx tsc --noEmit -p . && npm run build`. After the migration, open Reyting → OTMlar with a university picked.

## Rollback
Revert the commit. Without the migration the block is hidden.
