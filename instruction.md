# Migrate the legacy search index to the v2 ranking contract

Version 3.0.0 of this task runs against a live stack. You are upgrading
the search and recommendation index of a catalogue platform from the v1
exporter to the v2 contract. The workspace in `app/` contains the
`search_migration` package, a synthetic legacy export in
`app/data/legacy_index.json`, ranking configuration in
`app/data/config.json`, synonym groups in `app/data/synonyms.json`, and
sample queries with legacy results in `app/data/queries.json`. All data
is synthetic.

The package is split into focused modules. The contract behaviour
lives in `textnorm.py`, `documents.py`, `weights.py`, `indexer.py`,
`ranking.py`, `migration.py` and `validation.py`, supported by
`config.py`, `synonyms.py` and `sharding.py`. The infrastructure
modules are already wired and must keep working: `database.py` talks
to PostgreSQL through the real `pg8000.dbapi` driver when `PGHOST` is
set, `cache.py` talks to Redis through the real `redis.Redis` client
when `REDIS_HOST` is set, and `httpapi.py` serves real TCP HTTP through
`ThreadingHTTPServer`. `service.py` is the wiring point and registers
the HTTP handlers as injected callbacks, so HTTP behaviour follows the
indexing and ranking modules you fix. `app/main.py` is the composition
root that imports every module.

The compose stack defines five services on an internal bridge network.
`db` runs PostgreSQL 16.4 with the schema from `db/init/`. `cache`
runs Redis 7.2. `api` serves HTTP on port 8080 with `GET /health`,
`GET /search`, `GET /stats`, `GET /documents/<id>`, `POST /migrate`,
`POST /search` and `POST /validate`. `/health` performs a live
PostgreSQL `SELECT 1` and a live Redis `PING`. `POST /migrate` builds
the index, upserts every document into PostgreSQL and publishes the
manifest and document id set to Redis with a TTL. `solve` mounts only
the starting source in `app/`. `verify` runs the full suite including
live integration checks against the real database, cache and HTTP API.

Replace the behaviour of the contract modules so the public functions
below meet this contract exactly. Keep the real drivers and server in
place, close every database and cache connection in a `finally` block,
and do not special-case individual document ids or query strings.

## 1. Identifier and text normalisation

`canonical_id(raw)` returns the identifier stripped of surrounding
whitespace, lowercased, with every run of spaces or underscores replaced by
a single hyphen, repeated hyphens collapsed, and leading or trailing
hyphens removed. Non-string input returns an empty string.

`stem(token)` applies these rules in order and returns the result:
a token longer than 5 characters ending in `ing` loses that suffix; else a
token longer than 4 characters ending in `ed` loses that suffix; else a
token longer than 4 characters ending in `es` loses that suffix; else a
token longer than 3 characters ending in `s` but not `ss` loses the final
`s`. Shorter tokens are unchanged.

`tokenize(text, stopwords=())` folds accents to plain ASCII (so `café`
becomes `cafe`), lowercases, extracts runs of letters and digits, drops
tokens present in `stopwords` (compared after folding and lowercasing,
before stemming), stems the survivors, and preserves order and duplicates.
Non-string input returns an empty list. Hyphenated words split into parts.

## 2. Building the v2 index

`build_index(documents, config=None, synonyms=None)` returns a dict with
`version` 2, `documents`, `idf`, `shards`, and `manifest`.

Row handling, counted in `manifest.dropped`:

1. A row that is not a dict, has an empty canonical id, or has both an
   empty title and an empty body is `malformed` and skipped.
2. A row whose `deleted` value is truthy is `deleted` and skipped. The
   deleted check happens after the malformed check.
3. Rows sharing a canonical id are deduplicated. The winner is the row
   with the latest `updated_at`; ties go to the higher popularity; further
   ties go to the row appearing later in the input. Every losing row counts
   once as `duplicate`.

Field defaults for indexed documents: title and body default to empty
strings, tags default to an empty list (non-list tags are ignored, non
string tag entries are ignored), category defaults to `uncategorised`,
locale defaults to `und`, popularity is clamped to at least 0 (non numeric
popularity becomes 0), and an unparseable or missing `updated_at` becomes
the Unix epoch. Timestamps are ISO 8601 and may end in `Z`.

Each indexed document record contains: `id` (canonical), `title`, `body`,
`category`, `locale`, `popularity`, `updated_at` (normalised to
`YYYY-MM-DDTHH:MM:SSZ` in UTC), `shard`, `field_tokens` with `title`,
`tags`, and `body` token lists, and `term_weights` mapping each term to a
float rounded to 6 decimal places.

Term weights: for each field, every token occurrence adds the field boost
from `config.field_boosts` (defaults title 3.0, tags 2.0, body 1.0). Tags
are tokenized tag by tag and concatenated. Synonym expansion then adds, for
every indexed term that belongs to a synonym group, each other group member
(stemmed, and split on hyphens into parts) at `config.synonym_weight`
(default 0.5) times the term weight already accumulated, summed across all
source terms. Synonym groups may be given as a list of lists or as a dict
mapping a term to its alternatives.

`idf` maps every term in any document to
`log(1 + total_documents / document_frequency)` using the natural log,
rounded to 6 decimal places. With zero documents, `idf` is empty.

Sharding: `shard_count` comes from config (default 4, values below 1 raise
`ValueError`). A document shard is the first 8 hex digits of the SHA-256 of
its canonical id, interpreted as an integer, modulo `shard_count`.
`shards` is a list of `shard_count` sorted id lists covering every indexed
document exactly once.

`manifest` contains `input_count`, `indexed_count`, `dropped` with the
three counters, `shard_counts`, and `checksum`. The checksum is the SHA-256
hex digest of the canonical JSON encoding (sorted keys, compact separators)
of the list of document records sorted by id, where each record contributes
only `id`, `category`, `locale`, `popularity`, `updated_at`, `shard`, and
`term_weights`. Building the same input twice, or building from the same
rows in a different order with no duplicate or tie ambiguity, must produce
the same checksum.

## 3. Ranking

`search(index, query, config=None, synonyms=None, category=None,
locale=None, offset=0, limit=10)` returns a list of `{"id", "score"}`
dicts with scores rounded to 6 decimal places.

1. Negative `offset` or a `limit` below 1 raises `ValueError`.
2. Query terms are tokenized with the config stopwords. An empty term list
   returns an empty result.
3. Each query term contributes with weight 1.0, and each synonym of a query
   term contributes with weight `synonym_weight`. A term reached both
   directly and through a synonym keeps the higher weight.
4. A document matches when at least one weighted query term is present in
   its `term_weights`. Its text score is the sum over matched terms of
   `query_weight * idf[term] * log1p(term_weights[term])`, where a term
   missing from `idf` uses `log(2)`.
5. Add `phrase_bonus` (default 2.0) when the folded, lowercased query text
   with whitespace collapsed appears inside the folded, lowercased title,
   provided the query has at least two terms.
6. Add the recommendation signals: `popularity_weight` (default 0.15)
   times `log1p(min(popularity, popularity_cap))` with cap default 1000,
   plus `recency_weight` (default 0.3) times
   `0.5 ** (age_days / recency_half_life_days)`, half-life default 180.
   Age is measured from `updated_at` to `config.reference_time`; when no
   reference time is configured, use the newest `updated_at` in the index.
   Negative ages count as 0.
7. `category` and `locale` filters, when given, keep only exact matches.
8. Ordering is score descending, then popularity descending, then id
   ascending. Apply `offset` and `limit` after ordering.

## 4. File migration with checkpoints

`migrate_file(input_path, output_path, checkpoint_path, config=None,
synonyms=None, batch_size=25, fail_after_batches=None)` reads a JSON list
from `input_path` (a non-list payload raises `ValueError`; `batch_size`
below 1 raises `ValueError`), processes rows in batches, and after each
batch writes a checkpoint JSON containing at least `processed` (rows seen
so far) and `complete` false. When `fail_after_batches` is set, raise
`RuntimeError` after that many batches have been checkpointed, leaving the
checkpoint in place and not writing the output. A later call with the same
paths resumes from the checkpoint instead of restarting, and the final
index must equal the index built in one uninterrupted run. On success the
checkpoint is rewritten with `complete` true and `processed` equal to the
input length, the output JSON is written atomically (write to a temporary
sibling then rename), any previous output is first copied to
`output_path + ".bak"`, and the manifest dict is returned. Re-running a
completed migration is idempotent: the same checksum is produced.

`rollback(output_path)` restores `output_path + ".bak"` over the output
and returns True, or returns False when no backup exists.

## 5. Validation report

`validate_migration(index, queries, config=None, synonyms=None,
min_overlap=0.0, max_zero_result_rate=1.0)` runs each query entry
(`{"query": ..., "legacy_top": [...]}`) against the new index with a limit
equal to the larger of the legacy list length and 1, and returns
`query_count`, `mean_overlap_at_k`, `zero_result_rate`, and `passed`.
Overlap for one query is the size of the intersection of the new top ids
and the legacy ids divided by the legacy list length; queries with an empty
legacy list are excluded from the overlap mean but still count toward the
zero-result rate. With no queries, both rates are 0.0. `passed` is true
when the mean overlap is at least `min_overlap` and the zero-result rate is
at most `max_zero_result_rate`. Rates are rounded to 6 decimal places.


## 6. Constraints

The only third-party packages are the pinned drivers in
`requirements.lock`: `pg8000==1.31.2` and `redis==5.2.1` plus their
permissive transitive dependencies. Everything else is the Python
standard library. Deterministic output for identical input. No reading
of grading files, no hardcoded document ids, query strings, or expected
scores. When `PGHOST` is present the document store must execute real
SQL through `pg8000.dbapi`; when `REDIS_HOST` is present the cache must
issue real Redis commands through `redis.Redis`; the in memory
fallbacks exist only for local runs without those variables. The HTTP
service must keep listening on a real TCP port and `/health` must keep
probing both live dependencies. The package must import cleanly inside
the provided container, which contains the application source, the
database init SQL, the fixtures and this instruction file.
