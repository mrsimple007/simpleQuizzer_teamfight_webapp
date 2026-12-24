# 🎆 2026 year-in-review story (2026-12-24)

## What
- New `wrapped_api.py`: `GET /api/wrapped` returns the user's own 2026 numbers from `wrapped_2026_view` (bot repo `migrations/2027-01-07_wrapped_2026.sql`).
  - It checks types and sizes of every field and never returns user ids or anyone else's data.
  - Results are cached 10 minutes per user.
  - Open from 30 Dec 09:00 to 16 Jan 00:00 Tashkent. Outside that window it returns 409 (`soon` / `closed`). It returns 503 before the migration.
  - `WRAPPED_EARLY=1` opens it early, to check it on the real database.
- New `web/src/screens/Wrapped.tsx`: a full-screen story.
  - Slides: cover ("SimpleQuizzer bilan 2026-yilingiz"), numbers with an accuracy ring, 12 month calendars that light up day by day, top subjects, rank and creator, the family ("Siz SimpleQuizzer oilasidasiz", community totals, snow), and an end slide with Share.
  - Controls: tap right / left, hold to pause, 6.5 s per slide. Numbers count up. Reduced motion is respected.
  - Seasonal texts live in the screen file, not in `i18n.ts`.
- Routes: `#/wrapped`, `#/wrapped/demo`, start params `wrapped` and `wrapped_demo` (sample numbers, no API call). `getLang()` added to `i18n.ts`.
- Styles: `.wr-*` block at the end of `styles.css`. The Unbounded font is loaded from Google Fonts only on this screen.

### Update (same day)
- The story is open now, until 16 Jan, like the bot's `/2026`. `WRAPPED_EARLY` is gone. Before this, the real story answered 409 "soon" until 30 Dec, and the owner saw only the library button.
- The family slide shows the user's share: "Ulardan 148 tasi — sizniki", with the percent when it is at least 0.1%.
- Instagram-style motion: slides slide in from the right (from the left when going back) with a slight 3D turn. Their parts appear one after another, and holding a slide shrinks it a little to show the pause.

## Why
- Owner, 2026-12-24: the bot sends one teaser with "🎆 Ilovada ochish", and the app plays the year as a story. See the bot repo's ADR 0024 items 9–10.

## How to test
- `python3 -m pytest tests -q` (new `tests/test_wrapped_api.py`).
- `cd web && npx tsc --noEmit -p . && npm run build`.
- Any time: open `/app/?s=wrapped_demo` from Telegram (the bot's `/wrapped_preview demo` button).
- Real data before 30 Dec: set `WRAPPED_EARLY=1`, run the migration, then open `?s=wrapped`.

## Rollback
- Revert the commit. The bot's "📸 Shu yerda ko'rish" button still works without the app.
