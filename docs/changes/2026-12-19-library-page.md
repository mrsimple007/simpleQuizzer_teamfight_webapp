# Library page redesign (2026-12-19)

## What
`web/src/screens/Library.tsx` and the "📚 Library" block in `web/src/styles.css`. The header, Avtotest and action tiles stay as they were; the rest matches the new player and result pages:
- "Davom ettirish" card: honey frame, quiz cover, pulsing "Davom ettirish" label, % pill, fixed-size answer chips (they stretched before), progress bar with "12 / 30 javob" and mistakes, ▶ button.
- "Kutubxona" title with the quiz count; To'plamlar / Quizlar / Xatolar as one segmented control (`.lib-seg`; the name `.seg` is already used by the create screens).
- Search box with a clear (✕) button.
- Quiz rows are cards: a coloured cover with a subject emoji found from the title (🧬 biology, 🇬🇧 English, 🏛️ history, ⚗️ chemistry, ⚛️ physics, 🌍 geography, 📐 maths, 🚗 Avtotest…; otherwise the first letter on a colour picked from the title), title, "30 savol • 18-dekabr • 3 xato", and a small progress ring, or a green ✓ when finished.
- Collections: same row with ⌄, parts as buttons under it. Mistakes tab: coral count cover and a ↻ review button.
- Mini tiles slightly smaller text so "Kartochkalar" fits on one line.
- New: `play` icon; i18n `testsN`, `answeredShort` (uz, ru, en).

Logic and API calls are unchanged.

## How to test
Open the mini app home: continue a quiz, switch the three tabs, search and clear, open a collection and a part, open a quiz's mistakes. Check that the create screens (NewQuiz, SplitQuiz) still show their option buttons as before. Screenshot: `2026-12-19-library-page.jpg`.

## Rollback
Revert the commit; no API or data changes.
