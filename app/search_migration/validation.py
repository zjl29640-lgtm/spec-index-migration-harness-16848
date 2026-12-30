"""Validation reporting against legacy query results."""

from __future__ import annotations

from .ranking import search


def validate_migration(index, queries, config=None, synonyms=None,
                       min_overlap=0.0, max_zero_result_rate=1.0):
    entries = list(queries or [])
    overlaps = []
    zero_results = 0
    for entry in entries:
        legacy = list(entry.get("legacy_top") or [])
        found = search(index, entry.get("query", ""), config=config,
                       synonyms=synonyms, limit=max(len(legacy), 1))
        found_ids = [item["id"] for item in found]
        if not found_ids:
            zero_results += 1
        if legacy:
            overlaps.append(len(set(found_ids) & set(legacy)) / len(legacy))
    mean_overlap = round(sum(overlaps) / len(overlaps), 6) if overlaps else 0.0
    zero_rate = round(zero_results / len(entries), 6) if entries else 0.0
    return {
        "query_count": len(entries),
        "mean_overlap_at_k": mean_overlap,
        "zero_result_rate": zero_rate,
        "passed": mean_overlap >= min_overlap and zero_rate <= max_zero_result_rate,
    }
