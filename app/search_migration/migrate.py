"""Legacy v1 search index migration entry points.

This is the unmigrated baseline shipped inside the task container. The
functions below describe the v2 contract from instruction.md but still
behave like the old exporter: they keep raw rows, skip normalisation, and
rank by popularity alone. Replacing this module is the task.
"""

from __future__ import annotations

import json
import pathlib


def canonical_id(raw):
    return str(raw).strip()


def stem(token):
    return token


def tokenize(text, stopwords=()):
    return str(text).lower().split()


def build_index(documents, config=None, synonyms=None):
    docs = {}
    for row in documents:
        if isinstance(row, dict) and row.get("id"):
            docs[str(row["id"])] = dict(row)
    return {
        "version": 1,
        "documents": docs,
        "idf": {},
        "shards": [sorted(docs)],
        "manifest": {
            "input_count": len(documents),
            "indexed_count": len(docs),
            "dropped": {"deleted": 0, "malformed": 0, "duplicate": 0},
            "shard_counts": [len(docs)],
            "checksum": "",
        },
    }


def search(index, query, config=None, synonyms=None, category=None,
           locale=None, offset=0, limit=10):
    rows = sorted(
        index.get("documents", {}).values(),
        key=lambda d: -float(d.get("popularity", 0) or 0),
    )
    return [
        {"id": str(d["id"]), "score": float(d.get("popularity", 0) or 0)}
        for d in rows[offset:offset + limit]
    ]


def migrate_file(input_path, output_path, checkpoint_path, config=None,
                 synonyms=None, batch_size=25, fail_after_batches=None):
    rows = json.loads(pathlib.Path(input_path).read_text(encoding="utf-8"))
    index = build_index(rows, config=config, synonyms=synonyms)
    pathlib.Path(output_path).write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return index["manifest"]


def validate_migration(index, queries, config=None, synonyms=None,
                       min_overlap=0.0, max_zero_result_rate=1.0):
    return {
        "query_count": len(queries),
        "mean_overlap_at_k": 0.0,
        "zero_result_rate": 0.0,
        "passed": False,
    }


def rollback(output_path):
    backup = pathlib.Path(str(output_path) + ".bak")
    if not backup.exists():
        return False
    pathlib.Path(output_path).write_bytes(backup.read_bytes())
    return True
