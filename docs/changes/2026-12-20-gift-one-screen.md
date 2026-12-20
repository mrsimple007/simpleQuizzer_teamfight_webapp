# 🎁 Daily gift: one screen

## What
- After "Olish" the gift sheet closes at once, and a toast says what was added: "+10 ⭐ olindi. Ertaga yana keling…", plus " · 🧊" on day 7.
- The second screen ("+10 ⭐ olindi" with "Zo'r") is gone.

## Why
The owner saw the gift sheet "two times" (the claim screen, then the result screen) and asked for one.
- The server side was checked: on 20 Dec there were 11 claims from 11 users, so there are no double claims.
- `game_claim_gift` allows one claim a day per user, with a row lock.

## How to test
Open the app with today's gift not taken → "Olish" → the sheet closes, the toast shows, and the 🎁 button in the bar disappears.

## Rollback
Revert the commit.
