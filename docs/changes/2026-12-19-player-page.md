# Quiz player redesign

## What
`web/src/screens/Player.tsx` (markup only) and the "Player" block in `styles.css` are redone. Answering, saving, finishing and the shuffle work as before. Before/after: `2026-12-19-player-page.jpg`.

- **Header:** chunky close and shuffle buttons, the quiz title, and a big counter ("3/3").
- **Progress:** a thick bar with live ✓ (right) and ✗ (wrong) counts beside it.
- **Question:** on its own card with a blue "Savol N" pill. In mistakes review the pill shows the quiz name. Pictures sit on a white background.
- **Options:** the right answer gets a green ✓ mark and a wrong pick gets a red ✗ mark.
- **Feedback card:** 🎉 To'g'ri or 💡 "Noto'g'ri. To'g'ri javob: A", with the explanation below.
- **Bottom bar:** "Keyingi savol →", and "🏁 Yakunlash" on the last question.
- One new string, `wrongShort` (uz/ru/en), used as the screen-reader label of the ✗ count.

## How to test
- Run `npm run build`.
- Open a quiz and answer one question right and one wrong.
- Also check a multiple-answer question ("Tekshirish"), a question with a picture, mistakes review, the shuffle, and finishing.

## Rollback
Revert the commit and rebuild.
