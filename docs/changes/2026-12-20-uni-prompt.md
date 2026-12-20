# 🏛 The app asks for the university

## What
- `UniPrompt` (in `screens/Otm.tsx`, mounted in the tab shell) shows the university picker to users with no university, about a second after the app opens.
- **Never on top of another sheet:** the daily gift opens first, and the picker waits until it closes.
- **Not when arriving from an invite link** (`otmjoin_<id>`): the picker is already open there.
- The picker gets an intro line ("Kunlik 10, Avtotest va imtihonlardan yig'gan ballaring…") and a "Keyinroq" button. The search box doesn't take focus, so the phone keyboard doesn't cover the list.
- **Skipped:** asked again after 3 days, 3 times at most. This is stored per device in `localStorage.uni_prompt`; if storage is blocked, it doesn't ask.
- **Counted:** `POST /api/game/seen {"what":"uni_prompt"}` adds `uni_prompt_shown` (once a day per user) to `/app_stats`.

## Why
On 20 Dec only 6% of active users had a university, so the university rating can't work. The owner chose a skippable sheet on open.

## How to test
- A user with no university opens the app on the home screen: gift sheet → close → the university picker.
- Open with `?s=otm`: the picker comes up after about a second.
- "Keyinroq", then reload: not asked again (for 3 days).
- `python3 -m pytest tests -q` (91 pass).

## Rollback
Revert the commit. The `localStorage` key is harmless.
