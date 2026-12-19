# Premium and Profile tabs, flashcards, streak, weekly leaderboard

## What
- **4-tab bar:** Kutubxona · Yaratish · Premium · Profil. On a wide screen the sidebar has the same entries plus Kartochkalar and Xatolar.
- **Premium** (`screens/Premium.tsx`, `GET /api/premium`):
  - Shows the benefits and the 4 plans, with the 6-month plan marked "Eng foydali".
  - The pay button opens `t.me/<bot>?start=premium_<plan>`. The bot prices the plan again; the app never charges.
- **Profil** (`screens/Profile.tsx`, `GET /api/profile`, `GET /api/leaderboard`):
  - 🔥 Streak with a 7-day strip.
  - Stats: answers, accuracy, finished quizzes, created quizzes.
  - 🏆 Weekly leaderboard: correct answers since Monday (Tashkent time), first names only, and your own place even outside the top 20.
  - Premium status and an invite link (`?start=ref_<id>`).
- **Kartochkalar** (`screens/Flashcards.tsx`, `GET /api/flashcards`, `GET /api/flashcards/{id}`):
  - A flip card with the question on the front and the answer and explanation on the back.
  - "Bilaman" removes the card; "Takrorlash" puts it back at the end of the deck.
  - Answers are only given for quizzes you own or have played to the end. The Avtotest bank and other protected quizzes are always refused (403).
- **Home:** a 🔥 streak pill in the header, and Kartochkalar and Reyting tiles.
- **Activity counting:** each newly recorded answer in the app calls `bump_activity` after the reply (`profile_api.bump_activity_later`).
- New code: `profile_api.py` and `tests/test_profile_api.py`.

## Needs
Bot repo `migrations/2026-12-19_activity_streak_leaderboard.sql` must be run first. Without it, the streak shows 0, the leaderboard is empty and the stats are empty, but nothing breaks.

## How to test
- `python3 -m pytest tests -q`: 19 passed.
- `cd web && npm run build`: passes.
- Open the app and check:
  - The Premium tab: tapping a plan opens the bot at the payment step.
  - Profil: answer one question, then the streak shows 1 and you appear on the board.
  - Kartochkalar: lists your own and finished quizzes, and flips cards.
  - An Avtotest ticket in Kartochkalar is refused.

## Rollback
Revert the commit and rebuild `app_dist`. The database objects can stay.
