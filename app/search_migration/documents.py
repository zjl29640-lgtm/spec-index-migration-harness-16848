"""Catalogue row cleaning for the index builder."""

from __future__ import annotations

from datetime import datetime, timezone

from .textnorm import canonical_id

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def parse_timestamp(value):
    if not isinstance(value, str) or not value.strip():
        return EPOCH
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return EPOCH
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def format_timestamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clamp_popularity(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    if number != number:
        return 0
    return int(number) if float(number).is_integer() else number


def clean_rows(rows):
    documents = {}
    dropped = {"deleted": 0, "malformed": 0, "duplicate": 0}
    for row in rows:
        if not isinstance(row, dict):
            dropped["malformed"] += 1
            continue
        doc_id = canonical_id(row.get("id"))
        title = row.get("title") if isinstance(row.get("title"), str) else ""
        body = row.get("body") if isinstance(row.get("body"), str) else ""
        if not doc_id:
            dropped["malformed"] += 1
            continue
        if row.get("deleted"):
            dropped["deleted"] += 1
            continue
        tags = row.get("tags") if isinstance(row.get("tags"), list) else []
        documents[doc_id] = {
            "id": doc_id,
            "title": title,
            "body": body,
            "tags": [tag for tag in tags if isinstance(tag, str)],
            "category": row.get("category") or "uncategorised",
            "locale": row.get("locale") or "und",
            "popularity": clamp_popularity(row.get("popularity", 0)),
            "updated_at": format_timestamp(parse_timestamp(row.get("updated_at"))),
        }
    return documents, dropped
