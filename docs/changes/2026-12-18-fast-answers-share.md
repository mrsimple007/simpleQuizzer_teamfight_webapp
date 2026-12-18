# Faster answers, one-tap sharing, Avtotest page style

## What
- `/api/quiz/{id}/answer` and `/api/mistakes/answer` reply as soon as the answer is checked (the quiz is cached). Saving progress, the answer and the mistake now runs after the reply, in order per (user, quiz) (`_queue_write`). Every endpoint that reads that data waits for pending writes first (`_settled`, at most 15 s): quiz, finish, reset, mistakes and library.
- The player highlights the tapped option at once; if the answer fails, the highlight is cleared and a toast shows.
- Share: `shareQuiz()` uses `Telegram.WebApp.switchInlineQuery("quiz_<id>", [users, groups, channels])`. Telegram opens the chat picker with the bot's quiz card, like the bot's "Chatni tanlash". Clients older than 6.7 fall back to the share link. A new "Guruhga ulashish" button opens `t.me/<bot>?startgroup=groupquiz_<id>`.
- Avtotest page restyled ("night road"): a progress card whose lane fills with tickets passed, a UZ/RU switch, three action tiles and colour-coded ticket tiles. Reduced-motion is respected.

## Risks
- A write still pending when the server restarts is lost (one answer). Previously the user would have waited for it instead.
- `switchInlineQuery` needs inline mode on for the bot, which it already is for sharing.

## How to test
`python3 -m pytest tests/ -q`; `cd web && npm run build`. In Telegram, answer quickly through a quiz, then finish: all answers are counted. Share from the result screen: the chat picker opens.

## Rollback
Deploy the previous version.
