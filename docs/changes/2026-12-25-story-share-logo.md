# 📤 Share any 2026 story slide, and the logo in the app

## What
- Every slide of the 2026 story has a share button (bottom right; the last slide's big button opens the same
  sheet). The sheet offers **Storyga joylash** (Telegram 7.8+: `shareToStory` with a 1080x1920 picture of
  that slide, the slide's line as the caption, a link sticker for Premium users) and **Do'stga yuborish**
  (t.me/share with the slide's line and the bot link). The story pauses while the sheet is open.
- `POST /api/wrapped/share {slide, lang, demo}` draws the picture (`wrapped_cards/`, a copy of the bot's
  `src/wrapped_render.py` with its fonts and the logo badge) and keeps it 15 min in memory (max 80) under a
  random token; `GET /api/wrapped/img/<token>.jpg` serves it without login, because Telegram's servers
  fetch it. Only the user's own numbers; 8 pictures a minute per user.
- Logo: the badge in the story header, on the loading screen, in the attestation header, and as favicon
  (`web/public/brand`, served at `/app/brand`).
- `requirements.txt`: Pillow, qrcode (the pictures).

## Why
The owner asked for sharing on every story page and for the logo wherever the brand shows.

## How to test
`python3 -m pytest tests -q` (202 passed); `cd web && npx tsc --noEmit -p . && npx vite build`.
In Telegram on a phone: the bot's 2026 teaser → "Ilovada ochish" → the ➤ button on any slide →
"Storyga joylash" opens Telegram's Story editor with the slide's picture.

## Risks
- Pictures live in the server's memory: a restart drops links not yet fetched (the user taps again).
- `wrapped_cards/render.py` is a copy: a later change to the bot's cards needs copying again. Delete
  `wrapped_cards/` and the share route after 16 Jan 2027.

## Rollback
Revert the commit; the story keeps the end slide's chat share.
