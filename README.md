# spec-index-migration-harness

A Harbor-style task environment for a large-scale search and recommendation
index migration: a legacy v1 catalogue export must be upgraded to a v2
ranking contract covering normalisation, deduplication, synonym expansion,
field boosts, IDF, deterministic sharding, checkpointed file migration,
rollback, and validation reporting.

Layout:

1. `instruction.md` is the full task specification given to the solver.
2. `app/` is the only content copied into the solve container.
3. `solution/` holds the reference patch, a distinct alternative patch,
   and `solve.sh`.
4. `tests/` is the behaviour-only grading suite.
5. `milestones/` and `checkpoints/` hold the M1 to M4 breakdown, dependency
   graph, and replay checkpoints.
6. `docs/architecture.md` records the data flow, invariants, failure
   modes, and scaling notes behind the contract.
7. `eval_logs/` holds the verification entrypoint and the recorded evidence
   logs. Run `bash eval_logs/run_verify.sh` from the repository root to
   reproduce every check locally.

Everything is Python 3.12 standard library only and runs offline.
Licensing and provenance are in `LICENSING.md`; the code is MIT licensed.
