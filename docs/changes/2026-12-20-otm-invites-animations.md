# OTM board first, animated, and "invite friends to your university"

## What
- **OTMlar order**: the rating comes first, then the invite card, the "Mening universitetim" banner, today's ball, Kunlik 10 and ways to earn.
- **Podium animation**:
  - the blocks rise and the scores count up;
  - the university marks drop in;
  - #1 has rays, a crown, floating sparks and a slow float;
  - ▲▼ since yesterday, from `otm_rank_days_simplequiz`, cached per day; none on Mondays or before the first snapshot.
- **List**: rows slide in after the podium, and each row has a score bar that grows to its share of #1.
- **Invite card** (OTMlar, Mening OTM, Kunlik 10 result):
  - it says the gap to the place above ("#2 o'ringa chiqish uchun 436 ball kerak");
  - "+50 senga · +20 do'stingga";
  - "Chaqirish" opens Telegram's share sheet with a text that gives the rank, the goal and the link.
- **From an invite**: the bot's button opens `?s=otmjoin_<id>` → `#/rating/otm/<id>`. The picker opens with a "Do'stingiz universiteti" group on top. After it closes, the id is dropped from the hash, so a back or a reload does not reopen it.
- **Server**:
  - `POST /api/game/otm/invite` → `{start}` (409 without a university);
  - `set_university` claims the invite. The app gets `invite_bonus` only; the inviter's id stays on the server. The inviter gets a Telegram message (friend's first name only, HTML-escaped; errors log the type only).

## Why
Owner request. University rating matters more than the individual one, so it gets the strongest motion and comes first. The share button grows the university teams, and the points rule is in the bot's ADR 0011.

## How to test
- `python3 -m pytest tests -q` (90 pass).
- `cd web && npx tsc --noEmit -p . && npm run build`.
- In Telegram: Reyting → OTMlar. Watch the podium, then the rows. Tap "Chaqirish" and check the text.
- Open `?s=otmjoin_5` as a user of another university: the picker opens with that university on top.
- `prefers-reduced-motion` turns off the sparks, float and shine.

## Rollback
Revert the commit (`app_dist` is in it). The server works without the bot's migration: the claim fails and is logged, and setting the university still works.
