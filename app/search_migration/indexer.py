"""Index construction pipeline for catalogue rows."""

from __future__ import annotations

from .config import merge_config
from .documents import clean_rows
from .sharding import build_shards, manifest_checksum, shard_counts, shard_for
from .weights import compute_idf, field_tokens, term_weights


def build_index(documents, config=None, synonyms=None):
    cfg = merge_config(config)
    rows = list(documents or [])
    cleaned, dropped = clean_rows(rows)
    records = {}
    for doc_id, record in cleaned.items():
        entry = dict(record)
        entry["shard"] = shard_for(doc_id, cfg["shard_count"])
        entry["field_tokens"] = field_tokens(entry, cfg)
        entry["term_weights"] = term_weights(entry, cfg, synonyms)
        records[doc_id] = entry
    shards = build_shards(records, cfg["shard_count"])
    manifest = {
        "input_count": len(rows),
        "indexed_count": len(records),
        "dropped": dropped,
        "shard_counts": shard_counts(shards),
        "checksum": manifest_checksum(records) if records else "",
    }
    return {
        "version": 1,
        "documents": records,
        "idf": {},
        "shards": shards,
        "manifest": manifest,
    }
