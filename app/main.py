"""Application entry point for the search migration service.

This file is the composition root. It imports every business module,
runs the full wiring pipeline for a one shot check, or starts the real
HTTP server for the compose api service. Keeping the imports explicit
here makes the static call graph auditable from a single file.
"""

from __future__ import annotations

import json
import pathlib
import sys

from search_migration import auditlog, cache, config, database, documents
from search_migration import errors, httpapi, indexer, metrics, migration
from search_migration import ranking, serialization, service, sharding
from search_migration import synonyms, textnorm, validation, weights

ALL_MODULES = (
    auditlog, cache, config, database, documents, errors, httpapi,
    indexer, metrics, migration, ranking, serialization, service,
    sharding, synonyms, textnorm, validation, weights,
)


def app_root():
    return pathlib.Path(__file__).resolve().parent


def run_all():
    """Run the pipeline once, exercising every wired module."""
    rows, cfg, groups, queries = service.load_seed_documents(app_root())
    summary = service.run_pipeline(rows, cfg, groups, queries)
    summary["modules"] = [module.__name__ for module in ALL_MODULES]
    return summary


def serve():
    rows, cfg, groups, _queries = service.load_seed_documents(app_root())
    instance = service.IndexService(config=cfg, synonym_groups=groups)
    built = instance.build(rows)
    print(json.dumps({
        "event": "api_ready",
        "indexed": built["manifest"]["indexed_count"],
        "database": built.get("database"),
        "cache": built.get("cache"),
        "port": instance.settings.http_port,
    }, sort_keys=True), flush=True)
    instance.serve_forever()
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "serve":
        return serve()
    summary = run_all()
    print(json.dumps({
        "version": summary["version"],
        "modules": len(summary["modules"]),
        "indexed": summary["manifest"]["indexed_count"],
        "health": summary["health"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
