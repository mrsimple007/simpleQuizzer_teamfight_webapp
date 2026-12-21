# Rooms open 24 hours, playable alone

## What
- `room_store.py` (new): saves rooms and results in Supabase (`battle_rooms_simplequiz`,
  `battle_results_simplequiz`), loads them back after a deploy, sends the bot messages (your
  turn / duel result / group board) through the bot that can reach the user, closes rooms after
  24 h and deletes rows 3 days later. Every call is best effort: without the tables, rooms work
  in memory as before.
- `main.py`:
  - `ROOM_TTL_SECONDS` = 24 h; idle saved rooms leave memory after 1 h and load back on demand (`get_or_load`).
  - Play alone over the room WebSocket: `solo_start`, `solo_answer`, `solo_next` →
    `solo_question`, `solo_reveal`, `solo_done`. The server times each answer (2 s grace) and
    scores 500 + up to 500 for speed. Leaving resumes; a question whose time ran out is missed.
  - Live games save each player's result; the room returns to the lobby after 5 minutes
    instead of being deleted. Someone playing alone is taken out of the live lobby.
  - `GET /api/room/{id}`: `open`, `expires_in`, `results`; a closed room returns its results with `open: false`.
  - Events for /app_stats: `duel_solo_start`, `duel_solo`, `duel_done_alone`, `battle_solo`, `battle_board_sent`.
- `index.html` (room page): "▶️ Hozir yechish" card, results card, a results screen (your
  result, "waiting for your friend" / "you won" / the board), automatic team in group battles,
  "ochko" instead of "ball" for room points (ball is the university rating), uz/ru/en.

## Why
15 duel rooms → 1 played, 19 battles → 0 played in 7 days. See the bot repo's ADR 0016.

## How to test
`python3 -m pytest tests -q` (114; `tests/test_async_rooms.py` covers scoring, timing, resume,
duel messages, loading after a deploy, closed rooms, live results, the 24 h board).
Manually: the bot repo's `docs/changes/2026-12-21-async-duels-place-alerts.md`.

## Rollback
Revert the commit. Rooms created meanwhile stay in Supabase until the tables are dropped.
