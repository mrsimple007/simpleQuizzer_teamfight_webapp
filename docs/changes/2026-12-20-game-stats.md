# Counts for /app_stats (2026-12-20)

## What

- `game_api.event(kind)`: a fire-and-forget `game_event_bump` RPC (counts only, no user ids). If it fails, it logs one warning per process with the exception type only.
- `main.room_event(room, what)` counts `duel_*` or `battle_*`:
  - `room_bot`: `/api/create-room`, called by the bot;
  - `room_app`: `/api/battle`, from the mini app;
  - `started`: `run_quiz`;
  - `played`: `finish_quiz`, only with 2+ players.
- `POST /api/game/seen {"what": "rating"}`: the Reyting tab reports that it was opened. The server counts `rating_open` once a day per user (in memory) and refuses unknown screens. It is off when the game is off.
- `Rating.tsx` calls `api.seen("rating")` on mount and ignores errors.

The table, the RPC and the `/app_stats` text are in the bot repo: `migrations/2026-12-22_game_stats.sql`, `docs/changes/2026-12-20-daily-picker-v2-and-stats.md`.

## Why

To measure whether duels and the Reyting tab bring people in.

## How to test

- `python3 -m pytest tests -q` (`tests/test_events.py`).
- After the migration: open Reyting, start a ⚔️ duel and play it with a second account. Then run `SELECT * FROM game_events_simplequiz WHERE day = current_date;`.

## Rollback

Revert the commit. Without the migration, the bumps only fail quietly.
