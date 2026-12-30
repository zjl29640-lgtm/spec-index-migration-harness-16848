"""Deterministic shard assignment and manifest checksum helpers.

A document shard derives from the first eight hex digits of the
SHA-256 of its canonical id. The checksum covers the canonical JSON of
the sorted document records restricted to the contract fields, so two
builds of the same rows always agree byte for byte.
Placement stability: shard assignment depends only on the canonical id
and the shard count, never on input order, popularity or timestamps.
Rebuilding the same catalogue therefore reproduces the same shard
lists, and growing the shard count is the only operation that moves
documents between shards. The checksum field list is fixed by the
contract and excludes volatile data such as field tokens.
"""

from __future__ import annotations

import hashlib

from .serialization import canonical_bytes

CHECKSUM_FIELDS = (
    "id", "category", "locale", "popularity", "updated_at", "shard",
    "term_weights",
)


def shard_for(doc_id, shard_count):
    if int(shard_count) < 1:
        raise ValueError("shard_count must be at least 1")
    seed = hashlib.sha256(str(doc_id).encode("utf-8")).hexdigest()[:8]
    return int(seed, 16) % int(shard_count)


def build_shards(documents, shard_count):
    shards = [[] for _ in range(int(shard_count))]
    for doc_id in sorted(documents):
        shards[documents[doc_id]["shard"]].append(doc_id)
    for shard in shards:
        shard.sort()
    return shards


def checksum_payload(documents):
    return [
        {field: documents[doc_id][field] for field in CHECKSUM_FIELDS}
        for doc_id in sorted(documents)
    ]


def manifest_checksum(documents):
    return hashlib.sha256(canonical_bytes(checksum_payload(documents))).hexdigest()


def shard_counts(shards):
    return [len(shard) for shard in shards]
