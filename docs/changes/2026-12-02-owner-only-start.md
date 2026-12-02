# Owner-only start, verified players, answer checks

## What
- Only the room creator (`creator_id` from the bot) can start a battle. Other players see "Waiting for the host to start".
- Players are identified by Telegram Mini App `initData`, verified with HMAC on the server. The client can no longer choose its `user_id`.
- Answers count only for the current question and only until the server reveals the correct option.
- User text (names, team names, questions, options) is HTML-escaped in the page.
- `POST /api/create-room` can require an `X-Api-Secret` header (when `MULTIPLAYER_API_SECRET` is set).
- Limits: 6 teams (server and UI agree), team name 20 chars, 500 questions, 2000 active rooms.
- A player is removed on disconnect only in the lobby and only if they have no other open tab.

## Why
- `creator_id` was accepted but never stored, so anyone in the room could start.
- `user_id` came from the client: anyone could join as someone else.
- A player could wait for the reveal and then send the correct answer for 500 points.
- A team name like `<img onerror=...>` ran script for every player.

## Config (Railway)
- `TELEGRAM_BOT_TOKENS` (required): comma-separated tokens of every bot that opens this app (SimpleQuizzer, and 2_dmtt_quizzer if it uses this server). Without it nobody can join.
- `MULTIPLAYER_API_SECRET` (optional): same value in the bot's env. Set it in all bots before setting it here.
- `ALLOW_UNVERIFIED_INIT_DATA=1`: local development only.

## How to test
1. Bot: create a 1v1/team battle, open the room as creator: the Start button is active once 2 players are on different teams.
2. Open the invite as a second account: the button says "Waiting for the host to start".
3. Open the page URL in a normal browser: "Could not verify your Telegram account".

## Rollback
Revert this commit and redeploy. Env vars can stay; the old code ignores them.
