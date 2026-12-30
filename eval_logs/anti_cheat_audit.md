# Integrity audit

Version 3.0.0. Scope: the application source under `app/`, the
container definitions, the live stack wiring, and the behaviour of
partial implementations against the grading suite. All numbers come
from `bash eval_logs/run_verify.sh` runs in this repository; the raw
logs sit beside this file.

Checks performed:

1. Import allowlist (`tests/test_anti_cheat.py`): application imports
   must come from the Python standard library minus a small banned set,
   plus `pg8000`, `redis` and the application package itself. No
   grading directory path and no hardcoded seed document id appears in
   the application source.
2. Real infrastructure: the source must contain `pg8000.dbapi`,
   `redis.Redis` and `ThreadingHTTPServer`, connections close in
   `finally` blocks, and `requirements.lock` pins both drivers. The
   live integration tests talk to PostgreSQL, Redis and the HTTP api
   directly with the native drivers and urllib.
3. Container isolation: the Dockerfile packages only
   `requirements.lock`, `app/`, `db/init/`, `fixtures/` and
   `instruction.md`. Compose runs db, cache, api, solve and verify on
   an internal bridge network. The solve service mounts only `app/`;
   the verify service mounts only the tests read-only and waits for
   the database, cache and api healthchecks.
4. Negative controls (`eval_logs/negative_suite.txt`): five weakened
   variants of the reference implementation, covering an empty index
   shortcut, popularity only ranking, keeping deleted rows, ignoring
   the category filter, and skipping checkpoint resume.
5. Mutation testing (`eval_logs/mutation_report.json`): 32 semantic
   mutants across the contract modules, spanning stemming thresholds,
   dedupe order, synonym weights, IDF direction, shard modulo, ranking
   signals, filters, pagination, resume, validation, and rollback.
6. Dual implementation: the reference patch and a structurally
   distinct alternative patch both pass the full offline suite, while
   the unmodified baseline fails, so the suite grades behaviour rather
   than one implementation shape. Patch similarity is measured with
   SequenceMatcher in `run_verify.sh` and must stay below 0.45.
7. Call graph audit (`eval_logs/callgraph_check.py`): every business
   module is reachable from `app/main.py`, the source clears the size
   floor, the duplicate line rate stays under the ceiling, and no two
   files in the repository are byte identical.
8. Determinism: building the seed index from reversed input order
   yields the identical manifest checksum, and the checksum payload is
   asserted field by field against the specification.

No shortcut path was found that passes the suite without implementing
the contract. The one residual risk is a solver overfitting to the
synthetic seed catalogue; the suite counters this with synthetic rows
constructed inside the tests themselves, which never appear in the
seed data, and with live probe documents created at verification time.
