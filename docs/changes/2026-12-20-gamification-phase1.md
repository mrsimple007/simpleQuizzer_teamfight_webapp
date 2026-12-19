# Gamification phase 1 (2026-12-20)

The full note (what, why, rollout, rollback) is in the bot repo: `docs/changes/2026-12-20-gamification-phase1.md` and ADR 0009.

## This repo
- `game.py`: the rules as pure functions (XP curve, gift steps, freezes, 20 badges, shop prices).
- `game_api.py`: the `/api/game` routes and the hooks. Off (404) until `GAME_ENABLED=1`.
- `library_api.py`: the hooks for an answer, the first finish, a fixed mistake, a hand-written quiz and an app open.
- `profile_api.py`:
  - The streak bridges 🧊 frozen days.
  - The flashcards deck list uses one metadata query instead of a full load of each quiz.
- `main.py`: includes the game router.
- `web/src/game.tsx`: shared state, the gift sheet, the framed avatar with level ring, the game bar, badges and the shop.
- `Library.tsx` and `Profile.tsx` use it; the texts are in uz, ru and en.
- **Weekly rating with frames and levels; player cards.**
  - With the game on, `/api/leaderboard` uses `game_week_board`: the same ranking plus each player's level and frame. The rows never carry user ids.
  - Tapping a row opens `GET /api/game/player/{pos}?name=`. It works only for someone on this week's rating, and the server checks the row against the current board (409 if the rating moved).
  - The card shows the first name only, the frame, level, 🔥 streak, record and earned badges.
- **"Profilimni yashirish"** (`POST /api/game/privacy`): the name and score stay in the rating, but others can't open the card (403).
- Screenshots: `2026-12-20-gamification-profile.png`, `2026-12-20-gamification-rating-cards.png`.

## How to test
- `python3 -m pytest tests -q`: 48 passed.
- `cd web && npm run build`.
- With `GAME_ENABLED=1` and the migration run: open the app, claim the gift, answer questions, finish a quiz, then buy and wear a frame.

## Rollback
Unset `GAME_ENABLED`: the routes return 404, the app hides every game element and the old streak pill comes back. Or revert the commit.
