# Result page redesign (2026-12-19)

## What
`web/src/screens/Result.tsx` and the "🏁 Result" block in `web/src/styles.css`, in the same style as the new player:
- Header like the player: title, "Test yakunlandi", ✕ button.
- Hero card tinted by score (green ≥85%, honey 60–84%, coral <60%): ring that fills on open, 0–3 stars (≥40 / ≥70 / ≥90%), emoji and message. 100% says "Mukammal! Hammasi to'g'ri". Sparkles at ≥85% (off with reduced motion).
- Four colour stat tiles: right, wrong, skipped, time with average seconds per question.
- "Javoblar" map with counts: numbered chips up to 60 questions, small squares above that.
- Footer: "🧠 N ta xatoni takrorlash", then Qaytadan / Ulashish / Guruhga ulashish as three icon buttons.
- New i18n keys (uz, ru, en): `resPerfect`, `resMap`, `resPerQ`. The old `.ring`, `.result-head`, `.result-msg` styles were removed (used nowhere else).

Logic is unchanged: same data (`getLastResult`), same actions.

## How to test
Finish a quiz in the mini app at a high, medium and low score; open "Xatolar" from the result; restart, share and group share; finish a mistakes review (shows "Kutubxonaga"). Try a 100+ question quiz (squares map). Screenshot: `2026-12-19-result-page.jpg`.

## Rollback
Revert the commit; no API or data changes.
