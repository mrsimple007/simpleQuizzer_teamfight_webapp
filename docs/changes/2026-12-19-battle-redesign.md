# Team battle (Guruh testi) in the playful style

## What
The battle page (`index.html`) and its picker (`web/src/screens/BattlePick.tsx`) now use the same look as the rest of the mini app. Before/after: `2026-12-19-battle-redesign.jpg`.

**Stylesheet:** `index.html` has a new stylesheet with the same class names: Nunito, chunky blocks with a 3D edge, honey buttons.
- **Lobby:** a blue header card with the room code as keycaps, and team cards in the team's colour with a "Join" button in that colour.
- **Countdown:** a big honey coin.
- **Question:** a chunky score bar. The timer pill beats in the last 5 seconds. Answer options press down when tapped, and the player chips are solid green or red.
- **Results:** a honey card with a trophy, and 🥇🥈🥉 for the top 3 players.

**Script changes, display only:**
- team cards get `--tc` / `--ink` (team colour and the text colour on it);
- medals for ranks 1 to 3;
- Telegram header colour set to `#161c23`.

No game logic, WebSocket messages or API calls changed.

**Picker:** a slate hero tile, and quiz rows in the app's style.

## How to test
- `cd web && npm run build`
- Open "Guruh testi" in the app and pick a quiz.
- Join and switch teams, start with 2 players, answer, and let the timer run out.
- Finish the battle, then open "Stats" and "DOCX".

## Rollback
Revert the commit. Only `index.html`, `BattlePick.tsx` and the built `app_dist` change.
