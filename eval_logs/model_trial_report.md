# Isolated model trial report

The trial ran in a separate directory containing only `instruction.md`,
`task.yaml`, `Dockerfile`, `docker-compose.yml`, and `app/`. The grading
suite, both solution patches, the milestone checkpoints, and every
evaluation artifact were absent, matching what a solver receives inside the
container.

Findings from the read-through, recorded step by step in
`model_trial_log.jsonl`:

1. Every instruction clause maps to one of the eight exported functions in
   `search_migration/migrate.py`; no required behaviour lacks an entry
   point and no entry point lacks a specification.
2. The four places where a solver would most plausibly guess are pinned in
   the instruction: duplicate-row tie order (newest, then popularity, then
   later row), synonym members being stemmed and split on hyphens,
   checkpoint resume continuing from the recorded processed count, and the
   exact checksum payload fields.
3. The legacy baseline imports and runs, returning a version 1 index, so
   the starting state is a working exporter rather than a broken stub.
4. The seed data contains the edge rows the contract describes: a messy
   duplicate identifier, a deleted row, malformed rows, an accented title,
   negative popularity, and an unparseable timestamp.

Conclusion: the task is solvable from the isolated copy with the Python
standard library alone, and no instruction change was needed after the
trial. The clarifications above were already present in the instruction
text the trial read, which is the state a solver will see.
