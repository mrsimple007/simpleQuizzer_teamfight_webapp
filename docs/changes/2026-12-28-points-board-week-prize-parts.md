# Players board by points, weekly top 3 prize, long quizzes in parts

## What
- **👥 O'yinchilar** ranks and shows this week's **ball** (points), like the university board and the
  monthly certificates. Before: correct answers. "+N" next to a name is points from the last ~3 hours;
  player cards opened from this board show points.
- On top of the players tab: a monthly card. It shows the month's top 3 students (they get the
  personal certificates), days left, my gap to the top 3 (or "pick your university" when none is
  picked), the weekly prize (🥇 100 ⭐ · 🥈 60 ⭐ · 🥉 40 ⭐ + "Hafta chempioni"), and that certificates
  come on the 1st.
- New badge **Hafta chempioni** (`week_top3`, bit 40, 150 ⭐ once): a week in the players top 3.
  The ⭐ for the places are paid every Monday by the bot (bot repo `src/week_rewards.py`).
- **🧩 Parts**: quizzes with 31+ questions are played in even parts of about 20 (50 → 17/17/16):
  part tabs, the strip and the bar show the current part, and after a part's last question
  "Qism natijasi" shows that part's score with "Keyingi qism" / "Yakunlash". Answers are saved
  one by one as before; the end of the quiz is one result as before. Mistake reviews are not split.

## Why
Owner, 2026-12-28: one number everywhere (weekly top 3, its prize and the certificates), a reason to
win a week, and 50-question quizzes in the app were one long run.

## Needs
Bot repo `migrations/2027-01-14_week_rewards.sql` (game_week_board gets `ball` and ranks by it,
week_rewards_simplequiz, game_badge_stats.week_top3). Before it: the board keeps correct answers,
the badge waits.

## How to test
Rating → O'yinchilar: points on the podium and the list, the monthly card on top. Open a quiz with
50 questions: three part tabs; answer question 17 → "Qism natijasi".
`python3 -m pytest tests -q`; `cd web && npm run build`.

## Rollback
Revert the commit (the old app reads `correct`, which the board still returns).
