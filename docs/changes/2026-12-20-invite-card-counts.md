# Invite card: clearer rule and my invite counts

## What
- `GET /api/game/otm` returns `invites: {joined, picked}`: rows in `otm_invites_simplequiz` where `inviter_id` is the caller (joined = opened the bot from my link, picked = also chose my university). `null` when the user has no university or the table can't be read (the card then shows the rule only).
- `OtmInvite` lists two steps: "Do'sting havolang orqali botga kirsa: +5 ⭐ senga" and "Universitetingni tanlasa: +50 senga · +20 unga", then the counts, or "Faqat botga yangi kirganlar hisoblanadi" while there are none. uz/ru/en.
- The +5 ⭐ itself is given by the bot when the new user starts (bot repo, `reward_join`).

## Why
Users did not see anything happen after sharing; the rule (new users only, ball after the university pick) was not explained.

## How to test
`python3 -m pytest tests -q` (96 pass); `cd web && npx tsc --noEmit -p . && npm run build`; open Reyting → OTMlar with a university chosen.

## Rollback
Revert the commit (frontend and the `invites` field only; no migration).
