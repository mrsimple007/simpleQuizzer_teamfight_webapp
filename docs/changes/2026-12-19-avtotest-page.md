# Avtotest page redesign

## What
`web/src/screens/Avtotest.tsx` and the `.avt-*` styles in `styles.css` are redone. The data and the API are unchanged.
- **Header:** a 🚦 road-sign badge, the title and the UZ/RU switch.
- **Readiness card:**
  - A ring showing the % of tickets passed.
  - The count of passed tickets, with ✓ / ✗ / "qoldi" chips.
  - A night road where the 🚗 drives toward the 🏁 as tickets are passed.
- **Exam card:** a honey card with "20 savol · ≤2 xato · 25 daqiqa" and the start button. The time is exam size × seconds per question.
- **Actions:** solid colour tiles for Tasodifiy, Xatolar and Ulashish.
- **Tickets:**
  - Filter chips with counts: Hammasi / Yechilmagan / Xato / O'tilgan.
  - Each finished ticket shows a ✓ or ✗ mark.
- New uz/ru/en strings: `avtReady`, `avtLeftN`, `avtMinutesN`, `avtQuestionsN`, `avtMaxMistakesN`, `avtExamTitle`, `avtExamSub`, `fAll`, `fTodo`, `fFailed`, `fPassed`, `avtEmptyFilter`, `avtReadyHint`.

## How to test
- Run `npm run build`.
- Open Avtotest and switch between UZ and RU.
- Tap each filter, open a ticket, start the exam, and try Tasodifiy, Xatolar and Ulashish.

## Rollback
Revert the commit and rebuild.
