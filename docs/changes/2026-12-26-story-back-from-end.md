# 2026 story: go back from the last slide

## What
- A tap on the left side of the last slide goes to the previous slide, as on every other slide.
  The slide's buttons (share, watch again, close) work as before.
- The first slide no longer has a left tap area: there is nothing before it.

## Why
The tap areas were drawn only when the slide was not the last one, and the story plays on to the last slide
by itself. After watching it, the only way back was "Boshidan ko'rish", from the start.

## How to test
Open `/app/?s=wrapped_demo` from Telegram, go to the last slide, tap the left side: the slides go back one by one.
`python3 -m pytest tests -q`; `cd web && npm run build`.

## Rollback
Revert the commit.
