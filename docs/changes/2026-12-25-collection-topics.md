# 📑 Topics in a collection

## What
A test file with `Mavzu: X` lines is split by topic in the bot (bot repo: ADR 0026, `part_topics` on the collection).
- Collection screen: a list of topics; a tap opens the topic's parts, a one-part topic starts at once. The topic to go
  on with is open at first, and the main button names it. Question numbers start again in every topic.
- Library: "1148 savol · 17 mavzu". Share text of a collection: number of questions and topics.
- Quiz from file: the topics found with their counts before payment, and topic names on the finished parts.
- Result screen: "Keyingi: Yurak · 2-qism".
- API: `/api/collection` parts get `i, topic, tn, tparts` and the view gets `topics`; `/api/library` collections get `topics`;
  `/api/quiz/<id>/collection` gets `place` and `next_place`. Collections without topics are unchanged.

## How to test
`python3 -m pytest tests -q`; `cd web && npm run build`; open a topic collection from the bot's "📱 Ilovada ochish".

## Risks and rollback
Reads `quiz_collections_simplequiz.part_topics` (bot migration `2027-01-10_collection_topics.sql`): without the column
collections do not load. Rollback: revert the commit (`app_dist/` is part of it).
