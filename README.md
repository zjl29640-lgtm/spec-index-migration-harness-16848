# spec-index-migration-harness

Version 3.0.0. A Harbor-style task environment for a large-scale search
and recommendation index migration: a legacy v1 catalogue export must
be upgraded to a v2 ranking contract covering normalisation,
deduplication, synonym expansion, field boosts, IDF, deterministic
sharding, checkpointed file migration, rollback, and validation
reporting, backed by a live PostgreSQL, Redis and HTTP stack.

Layout:

1. `instruction.md` is the full task specification given to the solver.
2. `app/` is the starting business source. `app/main.py` is the
   composition root and `app/search_migration/` holds the modules.
3. `db/init/` holds the single PostgreSQL schema file applied by the
   database container on first start.
4. `fixtures/` holds small live seed documents and queries.
5. `requirements.lock` pins the real drivers: pg8000 for PostgreSQL
   and redis-py for Redis, plus their transitive dependencies.
6. `solution/` holds the reference patch, a distinct alternative
   patch, and `solve.sh`.
7. `tests/` is the behaviour and live integration grading suite.
8. `milestones/` and `checkpoints/` hold the M1 to M4 breakdown,
   dependency graph, and replay checkpoints with `verify.sh` scripts.
9. `docs/architecture.md` records the data flow, invariants, failure
   modes, and scaling notes behind the contract.
10. `eval_logs/` holds the verification entrypoint and the recorded
    evidence logs. Run `bash eval_logs/run_verify.sh` from the
    repository root to reproduce the offline checks locally.
11. `spdx_inventory.json` and `LICENSE_AND_PROVENANCE.md` record the
    dependency licences. The code is MIT licensed.

The compose stack runs PostgreSQL 16.4, Redis 7.2 and the HTTP api on
an internal bridge network. The verify service waits for all three to
report healthy, then runs the full suite with live infrastructure
required:

    docker compose run --rm verify

The solve service mounts only the starting source in `app/`. The api
image packages only `requirements.lock`, `app/`, `db/init/`,
`fixtures/` and `instruction.md`.
