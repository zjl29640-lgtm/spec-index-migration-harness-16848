"""Service orchestration across indexing, storage, cache and HTTP.

IndexService is the single wiring point. It builds indexes through the
indexer, persists them through the document store, publishes manifests
through the cache, answers searches through the ranking module and
exposes all of it to the HTTP adapter through injected callbacks that
are registered after construction. Every sibling module is exercised
by run_pipeline, which the entry points and the offline suite call.
Concurrency notes: builds swap the current index under a lock while
searches read the reference once, so a search always sees one complete
index generation. Persistence and cache publication happen after the
swap; a dependency failure therefore reports an error to the caller
while the in memory index remains searchable. Handler registration is
deliberately delayed until construction finishes, which is what makes
the injected callback dispatch possible.
"""

from __future__ import annotations

import pathlib
import tempfile
import threading

from . import auditlog, cache as cache_module, config as config_module
from . import database, documents, errors, httpapi, indexer, metrics
from . import migration, ranking, serialization, sharding, synonyms
from . import textnorm, validation, weights


class IndexService:
    def __init__(self, settings=None, config=None, synonym_groups=None):
        self.settings = settings or config_module.Settings()
        self.config = config_module.merge_config(config)
        self.synonyms = synonym_groups
        self.store = database.DocumentStore(self.settings)
        self.cache = cache_module.IndexCache(self.settings)
        self.metrics = metrics.MetricsRegistry()
        self.audit = auditlog.AuditLog()
        self.registry = httpapi.HandlerRegistry()
        self._lock = threading.Lock()
        self._index = None
        self._register_handlers()

    def _register_handlers(self):
        # Delayed registration: the adapter dispatches into these bound
        # methods, so the implementation modules they call can be
        # replaced without touching the HTTP layer.
        self.registry.register_all({
            "health": self.health,
            "stats": self.stats,
            "search": self.search_http,
            "document": self.document_http,
            "migrate": self.migrate_http,
            "validate": self.validate_http,
            "missing": self.missing_http,
        })

    def build(self, rows, config=None, synonym_groups=None, persist=True):
        cfg = config_module.merge_config(config or self.config)
        groups = self.synonyms if synonym_groups is None else synonym_groups
        with self.metrics.timed("build_index"):
            index = indexer.build_index(rows, config=cfg, synonyms=groups)
        with self._lock:
            self._index = index
            self.config = cfg
            self.synonyms = groups
        self.metrics.increment("indexes_built")
        self.audit.record(
            "index_built",
            indexed=index["manifest"]["indexed_count"],
            checksum=index["manifest"]["checksum"][:12],
            synonym_terms=synonyms.group_count(groups),
        )
        outcome = {"manifest": index["manifest"], "version": index["version"]}
        if persist:
            outcome["database"] = self.store.persist_index(index)
            outcome["cache"] = self.cache.publish_index(index)
            self.metrics.increment("indexes_persisted")
            self.audit.record("index_persisted",
                              stored=outcome["database"]["stored"])
        return outcome

    def current_index(self):
        with self._lock:
            if self._index is None:
                raise errors.NotFoundError("no index has been built yet")
            return self._index

    def search(self, query, category=None, locale=None, offset=0, limit=10):
        index = self.current_index()
        with self.metrics.timed("search"):
            results = ranking.search(
                index, query, config=self.config, synonyms=self.synonyms,
                category=category, locale=locale, offset=offset, limit=limit)
        self.metrics.increment("searches")
        self.audit.record("search", query=str(query), results=len(results))
        self.cache.record_query(query, results)
        return results

    def validate(self, queries, min_overlap=0.0, max_zero_result_rate=1.0):
        report = validation.validate_migration(
            self.current_index(), queries, config=self.config,
            synonyms=self.synonyms, min_overlap=min_overlap,
            max_zero_result_rate=max_zero_result_rate)
        self.metrics.increment("validations")
        self.audit.record("validated", passed=report["passed"],
                          queries=report["query_count"])
        return report

    def health(self):
        database_status = self.store.ping()
        cache_status = self.cache.ping()
        healthy = database_status["status"] in ("ok", "memory") and \
            cache_status["status"] in ("ok", "memory")
        if self.settings.require_live:
            healthy = database_status["status"] == "ok" and \
                cache_status["status"] == "ok"
        payload = {
            "status": "ok" if healthy else "degraded",
            "version": "3.0.0",
            "database": database_status,
            "cache": cache_status,
            "settings": self.settings.public_summary(),
            "routes": httpapi.route_table(),
        }
        return (200 if healthy else 503), payload

    def stats(self):
        index = self._index
        return {
            "version": "3.0.0",
            "manifest": index["manifest"] if index else None,
            "database": self.store.counts(),
            "cache": self.cache.stats(),
            "cached_manifest": self.cache.cached_manifest(),
            "metrics": self.metrics.snapshot(),
            "audit": self.audit.summary(),
            "handlers": self.registry.names(),
            "schema_tables": self.store.schema_tables(),
            "cache_keys": self.cache.key_summary(),
            "recent_builds": auditlog.filter_events(self.audit.recent(50), "index_built"),
        }

    def search_http(self, query, category=None, locale=None, offset=0, limit=10):
        results = self.search(query, category=category, locale=locale,
                              offset=offset, limit=limit)
        return {"query": query, "results": results, "count": len(results)}

    def document_http(self, doc_id):
        canonical = textnorm.canonical_id(doc_id)
        record = self.store.fetch_document(canonical)
        if record is None and self._index is not None:
            record = self._index["documents"].get(canonical)
        if record is None:
            raise errors.NotFoundError("document not found: %s" % canonical)
        return {"document": serialization.json_ready(record)}

    def migrate_http(self, body):
        errors.require(isinstance(body, dict), "body must be an object")
        rows = body.get("documents")
        errors.require(isinstance(rows, list), "documents must be a list")
        return self.build(rows, config=body.get("config"),
                          synonym_groups=body.get("synonyms"))

    def validate_http(self, body):
        queries = body.get("queries") or []
        errors.require(isinstance(queries, list), "queries must be a list")
        return self.validate(
            queries,
            min_overlap=float(body.get("min_overlap", 0.0)),
            max_zero_result_rate=float(body.get("max_zero_result_rate", 1.0)))

    def missing_http(self, path):
        raise errors.NotFoundError("unknown route: %s" % path)

    def create_http_server(self, host=None, port=None):
        return httpapi.create_server(
            host or self.settings.http_host,
            self.settings.http_port if port is None else port,
            self.registry)

    def serve_forever(self):
        server = self.create_http_server()
        self.audit.record("http_serving", port=self.settings.http_port)
        try:
            server.serve_forever()
        finally:
            server.server_close()


def load_seed_documents(root):
    """Load bundled catalogue rows and ranking inputs from disk."""
    base = pathlib.Path(root)
    rows = serialization.load_json(base / "data" / "legacy_index.json", [])
    cfg = serialization.load_json(base / "data" / "config.json", {})
    groups = serialization.load_json(base / "data" / "synonyms.json", [])
    queries = serialization.load_json(base / "data" / "queries.json", [])
    return rows, cfg, groups, queries


def run_pipeline(rows=None, config=None, synonym_groups=None, queries=None):
    """Exercise every module once and return a compact summary.

    This is the runtime wiring proof used by the entry points: text
    normalisation, document cleaning, weighting, sharding, indexing,
    ranking, file migration with rollback, validation, persistence,
    caching, metrics, audit and the HTTP route table all run here.
    """
    cfg = config_module.merge_config(config)
    sample_rows = list(rows or [])
    cleaned, dropped = documents.clean_rows(sample_rows)
    probe = {
        "canonical": textnorm.canonical_id("  Sample_Item  "),
        "stem": textnorm.stem("running"),
        "tokens": textnorm.tokenize("Wireless earbuds", cfg["stopwords"]),
        "phrase": textnorm.phrase_text("  Wireless   Earbuds "),
        "synonym_terms": synonyms.group_count(synonym_groups),
        "cleaned": len(cleaned),
        "dropped": dropped,
    }
    if cleaned:
        first = next(iter(cleaned.values()))
        probe["field_tokens"] = weights.field_tokens(first, cfg)
        probe["term_weights"] = weights.term_weights(first, cfg, synonym_groups)
        probe["shard"] = sharding.shard_for(first["id"], cfg["shard_count"])
    service = IndexService(config=cfg, synonym_groups=synonym_groups)
    built = service.build(sample_rows)
    index = service.current_index()
    probe["idf_terms"] = len(weights.compute_idf(index["documents"]))
    probe["checksum"] = sharding.manifest_checksum(index["documents"]) \
        if index["documents"] else ""
    probe["shard_counts"] = sharding.shard_counts(index["shards"])
    probe["fingerprint"] = serialization.fingerprint(built["manifest"])
    results = service.search("wireless earbuds", limit=5) if sample_rows else []
    report = service.validate(queries or [])
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        source = base / "legacy.json"
        output = base / "index_v2.json"
        checkpoint = base / "checkpoint.json"
        serialization.atomic_write_json(source, sample_rows)
        manifest = migration.migrate_file(
            source, output, checkpoint, config=cfg, synonyms=synonym_groups)
        rolled_back = migration.rollback(output)
    health_status, health = service.health()
    summary = {
        "version": "3.0.0",
        "probe": probe,
        "manifest": built["manifest"],
        "database": built.get("database"),
        "cache": built.get("cache"),
        "results": results,
        "validation": report,
        "file_manifest": manifest,
        "rolled_back": rolled_back,
        "health_status": health_status,
        "health": health["status"],
        "stats": service.stats(),
        "recent_audit": service.audit.recent(5),
        "error_shape": errors.error_payload(errors.ValidationError("probe"))[1],
    }
    return summary
