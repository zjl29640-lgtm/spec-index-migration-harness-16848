# Architecture and migration design notes

## Data flow

The legacy export is a JSON list of catalogue rows. `build_index` cleans and
deduplicates the rows, tokenizes title, tags, and body with accent folding,
stopword removal, and stemming, applies field boosts, expands synonyms at a
reduced weight, computes inverse document frequency across the surviving
documents, assigns each document to a deterministic hash shard, and emits a
manifest whose checksum covers the canonical document records.
`migrate_file` wraps the same build in batches, writing a checkpoint after
each batch so an interrupted run resumes from the recorded processed count
instead of restarting, then writes the output atomically and keeps the
previous output as a backup for `rollback`. `search` ranks with text
relevance, an exact phrase bonus, and capped popularity plus recency decay
signals. `validate_migration` compares the new top results with the legacy
top results per query and gates on overlap and zero-result rate.

## Invariants the tests pin

1. Determinism: identical input, in any row order without duplicate
   ambiguity, yields the identical manifest checksum.
2. Accounting: input rows equal indexed documents plus deleted, malformed,
   and duplicate drops, with no row counted twice.
3. Shard coverage: every indexed document appears in exactly one shard and
   shard lists are sorted.
4. Resume equivalence: an interrupted and resumed migration produces the
   identical checksum to an uninterrupted run, and resume continues from
   the checkpoint rather than restarting.
5. Signal bounds: popularity influence is capped, recency influence decays
   with a configurable half-life, and neither signal can make a non-matching
   document appear.
6. Isolation: the solve service mounts only `app/`, the api image
   packages only the lock file, the application source, the database
   init SQL, the fixtures and the instruction, and every service runs
   on an internal bridge network with no external egress.
7. Live wiring: with `PGHOST` set, documents are upserted into real
   PostgreSQL through pg8000; with `REDIS_HOST` set, the manifest and
   document id set are published to real Redis with a TTL; the HTTP
   adapter dispatches through injected service callbacks, and every
   connection closes in a `finally` block.

## Failure modes covered

Malformed rows, missing identifiers, empty title and body, deleted rows,
duplicate identifiers with messy casing and separators, negative or
non-numeric popularity, unparseable timestamps, accented text, hyphenated
synonyms, empty and stopword-only queries, invalid pagination, non-list
migration input, interruption mid-migration, and rollback with and without
a backup each have a dedicated test.

## Scaling notes for the production analogue

The task-sized implementation keeps the index in memory, but the contract
mirrors the production migration pattern: batch checkpoints bound the work
lost to an interruption, deterministic sharding keeps document placement
stable across rebuilds so shard-level diffs stay small, the manifest
checksum gives a single value to compare between environments, atomic
rename prevents readers from seeing a partial index, the backup file gives
a one-step rollback, and the validation report provides the go or no-go
signal before traffic shifts to the new index. In production the same
stages would stream rows instead of loading a list, persist checkpoints in
object storage, and build shards in parallel; none of that changes the
observable contract tested here.

## Seed catalogue outcome

Migrating the bundled seed export indexes 61 of 66 rows, dropping 1 deleted
row, 3 malformed rows, and 1 duplicate. Shard counts are 11, 16, 13, and
21 across the four shards, the vocabulary holds 118 terms, and the manifest
checksum is
`9e535a9c94f19fc20eba564c864b0f4bff896cb79664155aefcc91a3b2d6b49c`.

## Live stack

Version 3.0.0 runs five compose services. PostgreSQL 16.4 applies the
single schema file in `db/init/` on first start and answers `pg_isready`
healthchecks. Redis 7.2 answers `redis-cli ping`. The api service
builds the seed index at startup, persists it to PostgreSQL, publishes
the manifest to Redis, and serves `/health`, `/search`, `/stats`,
`/documents/<id>`, `/migrate` and `/validate` over real TCP through
`ThreadingHTTPServer`. The verify service waits for the database,
cache and api healthchecks, then runs the full suite with
`REQUIRE_LIVE_INFRA=1`, so the live integration tests exercise the real
drivers and endpoints end to end. The in memory store and cache exist
only for local runs without `PGHOST` and `REDIS_HOST`.
