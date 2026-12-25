# 🎓 Attestation in the Mini App

## What
- New screen `#/att` (start param `att`, the bot's "📱 Ilovada ochish"; a tile in Kutubxona):
  a hero with the exam structure (35 + 5 + 10 = 100 points), "Davom etish", steps
  subject → category → section, a featured full exam card, prices or "Bepul", and "Mening natijalarim"
  (last, best, trend, a 0–100 threshold bar, the gap to the next category).
- While the bot makes the test: a full-screen "Test tayyorlanmoqda" with a progress bar and steps,
  then the player opens the quiz.
- After an attestation test, the result screen leads with the score card: /100, verdict, threshold bar,
  "+N ball" to the next goal, per-part bars for the full exam, "Yangi rekord";
  buttons "Yangi savollar" and "Natijalarim".
- API (`attestation_api.py`): `GET /api/att`, `POST /api/att/job`. The finish endpoint stores the result
  once via `att_record` (score from the stored progress, per-part from the questions' `att_section`)
  and returns it as `attestation`.

## Why
Teachers join through the attestation link and the app had nothing for them.

## Needs
Bot repo `migrations/2027-01-09_attestation_pro.sql` and the bot deploy with `process_job`.
Without the migration: the screen loads (no history), but jobs are refused by the table's `kind` check.

## How to test
`python3 -m pytest tests -q` (193 passed); `cd web && npx tsc --noEmit -p . && npx vite build`.
In Telegram: the bot's 🎓 Attestatsiya → "📱 Ilovada ochish" → pick → Boshlash → solve → result card.

## Rollback
Revert the commit (the screen, the router and the finish hook go together). Data stays in the bot's tables.
