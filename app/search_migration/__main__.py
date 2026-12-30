"""Module entry point: serve HTTP or run the wiring pipeline once.

Usage:
    python3 -m search_migration serve
    python3 -m search_migration check
"""

from __future__ import annotations

import json
import pathlib
import sys

from . import auditlog, cache, config, database, documents, errors, httpapi
from . import indexer, metrics, migration, ranking, serialization, service
from . import sharding, synonyms, textnorm, validation, weights


def _seeded_service():
    root = pathlib.Path(__file__).resolve().parents[1]
    rows, cfg, groups, _queries = service.load_seed_documents(root)
    instance = service.IndexService(config=cfg, synonym_groups=groups)
    instance.build(rows)
    return instance


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = args[0] if args else "check"
    modules = [
        auditlog, cache, config, database, documents, errors, httpapi,
        indexer, metrics, migration, ranking, serialization, service,
        sharding, synonyms, textnorm, validation, weights,
    ]
    if mode == "serve":
        instance = _seeded_service()
        print("serving on port %d with %d modules wired"
              % (instance.settings.http_port, len(modules)), flush=True)
        instance.serve_forever()
        return 0
    root = pathlib.Path(__file__).resolve().parents[1]
    rows, cfg, groups, queries = service.load_seed_documents(root)
    summary = service.run_pipeline(rows, cfg, groups, queries)
    print(json.dumps({
        "version": summary["version"],
        "modules": len(modules),
        "indexed": summary["manifest"]["indexed_count"],
        "health": summary["health"],
        "database": summary["database"],
        "cache": summary["cache"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
