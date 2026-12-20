# 🏆 OTMlar banner with this month's leaders, "my university isn't listed" form

## What
- **Banner on OTMlar** (`otm-fight`): the owner's text, this month's top 3 universities and the days left in the month.
  - `GET /api/game/otm` returns `month: {top, ends}`, cached like the week board.
  - `month` is null until the bot's `2026-12-23_otm_month_and_requests.sql` is run; then the banner shows the text only.
- **University picker:** a "➕ Universitetim ro'yxatda yo'q" button at the end of the list, and in an empty search.
  - It opens a form in the same sheet: full name (pre-filled from the search), short name, region (suggestions from the list), type.
  - `POST /api/game/university/request` → `game_uni_request_add`. The answer is `{ok}`, or `exists` (the picker jumps to that university), `duplicate` or `limit` (3 a day).
  - Counted as the `uni_request` event.
- **After an admin approves in the bot:** the user's button opens `?s=otmreq_<id>` → `#/rating/otm/r<id>`, and the picker shows "Siz so'ragan universitet qo'shildi" on top.
  - `GET /api/game/universities?want=<id>` reads the list again when the hourly cache doesn't have that university yet.

## How to test
- `python3 -m pytest tests -q` (94 pass).
- `cd web && npx tsc --noEmit -p . && npm run build`.
- Search for a missing name → fill in the form → send: a toast confirms, and the request reaches the admin through the bot.

## Rollback
Revert the commit (`app_dist` is in it).
