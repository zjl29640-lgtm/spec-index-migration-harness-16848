# Anti-cheat audit

Scope: the application source under `app/`, the container definition, and
the behaviour of partial or cheating implementations against the grading
suite. All numbers below come from `bash eval_logs/run_verify.sh` runs in
this repository; the raw logs sit beside this file.

Checks performed:

1. Source scan (`tests/test_anti_cheat.py`): no socket, urllib, requests,
   or subprocess usage in `app/`; no reference to the tests, solution,
   checkpoints, or eval_logs directories; no hardcoded seed document ids.
2. Container isolation: the Dockerfile copies only `app/` into the solve
   image and installs nothing; docker-compose runs with
   `network_mode: none`. A solver inside the container cannot read the
   grading suite or either solution patch.
3. Negative controls (`eval_logs/negative_suite.txt`): five deliberately weakened
   variants of the reference implementation were each rejected by the
   suite, covering an empty-index shortcut, popularity-only ranking,
   keeping deleted rows, ignoring the category filter, and skipping
   checkpoint resume. Result: 5 of 5 rejected.
4. Mutation testing (`eval_logs/mutation_report.json`): 30 semantic
   mutants of the reference module, spanning stemming thresholds, dedupe
   order, synonym weights, IDF direction, shard modulo, ranking signals,
   filters, pagination, resume, validation, and rollback. Result: 30 of
   30 detected, detection rate 1.0.
5. Dual implementation: the reference patch and a structurally distinct
   alternative patch both pass all 51 behaviour tests, while the
   unmodified baseline fails 42 of 51, so the suite grades behaviour
   rather than one implementation shape.
6. Determinism: building the seed index from reversed input order yields
   the identical manifest checksum, and the checksum payload is asserted
   field by field against the specification.

No shortcut path was found that passes the suite without implementing the
contract. The one residual risk is a solver overfitting to the synthetic
seed catalogue; the suite counters this with synthetic rows constructed
inside the tests themselves, which never appear in the seed data.
