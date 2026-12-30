"""Query ranking over a built index."""

from __future__ import annotations

from .config import merge_config
from .textnorm import tokenize


def search(index, query, config=None, synonyms=None, category=None,
           locale=None, offset=0, limit=10):
    if offset < 0 or limit < 1:
        raise ValueError("offset must be non-negative and limit at least 1")
    cfg = merge_config(config)
    terms = tokenize(query, cfg["stopwords"])
    if not terms:
        return []
    rows = []
    for record in index.get("documents", {}).values():
        if category is not None and record.get("category") != category:
            continue
        if locale is not None and record.get("locale") != locale:
            continue
        rows.append(record)
    rows.sort(key=lambda record: (-float(record.get("popularity", 0) or 0),
                                  record.get("id", "")))
    page = rows[offset:offset + limit]
    return [{"id": record["id"],
             "score": round(float(record.get("popularity", 0) or 0), 6)}
            for record in page]
