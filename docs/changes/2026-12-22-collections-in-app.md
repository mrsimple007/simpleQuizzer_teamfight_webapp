# Collections and shared quizzes in the app (2026-12-22)

## What
- **Collection screen** `web/src/screens/Collection.tsx` (route `#/col/<id>`; the bot opens it with `?s=c_<uuid>`):
  - progress track, "N/M qism yechildi" and the average %;
  - a "Davom etish / Boshlash: N-qism" button;
  - every part with its range (1–50), state (best %, a progress ring, or not started) and a "davom eting" mark;
  - a share button (`t.me/<bot>?start=col_<id>`).
- **Result screen**: after a part, a green "Keyingi: N-qism" card plus a button back to all parts. After the last part: "Oxirgi qism tugadi!".
- **Library**: a collection opens its screen (the inline part buttons are gone). Collections from others that the user opened in the bot are listed after their own, marked "Ulashilgan".
- API (`library_api.py`):
  - `GET /api/collection/{id}`: a uuid only, else 404. Returns the parts with sizes, the user's progress (`quiz_progress_simplequiz`), the best % (`quiz_attempts`), done/avg/next.
  - `GET /api/quiz/{id}/collection`: the part's position via `find_collection_for_part`, null when the quiz is in no collection or on error.
  - `/api/library`: `collections[].mine`, plus others' collections from the bot's `open` events (newest first, at most 50; [] on error).
- i18n: `collection`, `col*` keys in uz, ru and en. CSS: `.col-*`; the unused `.lib-parts` styles are removed.

## Why
- See the bot's ADR 0021: shared quizzes and collections should be solvable in the app, not only in the chat.

## How to test
- `python3 -m pytest tests -q` (173 pass; `tests/test_collections.py` has 9 new tests covering uuid check, sizes, best %, ranges/states/next, all done, position, opened ids, mine flag).
- `cd web && npx tsc --noEmit -p . && npm run build`.
- By hand: open a collection from the bot's "📱 Ilovada ochish" button and solve part 1 → the result offers part 2 → the collection shows part 1 done with its %. Open someone else's collection in the bot, then the app library: it is listed as "Ulashilgan".

## Access
- Every route needs the verified Telegram user; progress and attempts are read for that user only. A collection is readable by anyone with its id, same as the bot's `col_` link.

## Rollback
- Revert the commit and redeploy. No schema changes here (the bot's index migration is optional).
