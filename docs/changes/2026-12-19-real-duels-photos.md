# ⚔️ Real 1v1 duels, 🖼 profile photos in ratings

## What
- **Duel rooms.** "⚔️ Duel" from the app and the bot's 1v1 (private chat, inline card) used to open the team battle page ("Pick your team", 3 teams). A room now has `mode`:
  - `"team"` (default): unchanged, for groups and "Guruh testi".
  - `"duel"`: two sides. The creator is on one, the first friend on the other. Nobody picks a team; the page shows "Muslimbek VS Dilnoza" (a dashed "Raqib · kutilmoqda…" until the friend arrives). The host gets "Duelni boshlash", the friend sees "Muslimbek boshlashini kutyapmiz". A third person gets "Bu duelda allaqachon ikki o'yinchi bor". Results name the winner ("Dilnoza g'olib!").
- **Draws.** A tie for first place (any room) now shows "Durang" instead of naming the first team.
- **Profile photos.** The players board, the podium and a university's students show Telegram profile photos. Without a photo, the level-coloured letter stays. Your own photo in Kutubxona and Profile comes from Telegram's launch data.
- **Letters.** Names written in "fancy" Unicode (𝒦𝒶𝓇𝒾𝓂𝑜𝓋𝒶) or starting with an emoji showed "▯": the first character was cut in half. Now 𝒦 → K and 🌸 stays 🌸 (`initial()`, in the app and on the battle page).

## Privacy and security
- The app never gets user ids or the bot token. It asks for the photos of the board it is showing (`GET /api/game/avatars`, `GET /api/game/otm/{id}/avatars`). The server answers with small JPEG data URLs keyed by board position.
- Hidden profiles ("Profilimni yashirish") get no photo. Telegram only gives a bot a photo when the user's own privacy settings allow it.
- The token is only used server-side (`avatar.py`). Errors are logged by exception type only, since httpx puts the URL (with the token) in its messages; a test checks this.
- Cache: in memory, at most 800 users (≈ 8 KB each), 6 h (no photo: 1 h). JPEG only, at most 150 KB each.

## How
- `main.py`: `Room.mode`, `duel_side()`, duel teams, `mode` in create-room / `/api/battle` / `/api/room` / `room_state`, persisted; tie → draw.
- `index.html`: `setMode()`, `joinDuel()`, `renderDuel()`, duel texts (uz/ru/en), winner name, `initial()`.
- `avatar.py` (new), routes in `game_api.py` / `game2_api.py`.
- Web: `api.battle(quizId, "duel")`, `boardAvatars`, `otmAvatars`, `GameAvatar photo`, `initial()`, `myPhoto()`.
- Bot (other repo): `create_multiplayer_room(..., mode)`; 1v1 in private chats and `battle_info_` → `"duel"`; group battles stay `"team"`.

## How to test
1. `python3 -m pytest tests -q` → 73 pass; `cd web && npx tsc --noEmit -p . && npm run build`.
2. ⚔️ from the app or the bot → the room shows "you VS opponent", with no team picking. Send the link → the friend lands on the other side → start → the result names the winner. A third account → "already two players".
3. Reyting → O'yinchilar: photos appear a moment after the list (letters first).

## Risks
- The first open of a board makes up to 3 Telegram calls per player (5 at a time) until the cache warms. The board shows at once; photos follow.
- If the app was opened from a bot other than the main one, that bot may not see some photos, and the letter stays.
- Deploy order doesn't matter: an old server ignores `mode` (you get a team room as before); an old bot doesn't send it.

## Rollback
Revert the commit. No data changes.

![Duel lobby](img/duel/7_lobby_vs.jpg) ![Photos](img/duel/10_avatars.jpg)
