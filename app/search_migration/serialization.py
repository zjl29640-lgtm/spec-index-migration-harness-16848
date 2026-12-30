"""Canonical JSON encoding and atomic file writes.

The manifest checksum, checkpoint fingerprints and cache payloads all
depend on one canonical encoding: sorted keys, compact separators and
UTF-8 output. Centralising it here keeps every producer byte identical.
Atomic writes go to a temporary sibling file, are flushed to disk and
then renamed over the destination so a crash never leaves a torn file.
Encoding policy: canonical JSON sorts keys at every depth, uses
compact separators and keeps non ASCII text unescaped before UTF-8
encoding. The same bytes feed checksums, checkpoint fingerprints and
cache payloads. Pretty printed files still sort keys so diffs between
two migration outputs stay minimal and reviewable.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib


def canonical_json(value):
    """Encode value as canonical JSON text."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def canonical_bytes(value):
    return canonical_json(value).encode("utf-8")


def sha256_hex(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    """Stable fingerprint of any JSON serialisable value."""
    return sha256_hex(canonical_bytes(value))


def load_json(path, default=None):
    target = pathlib.Path(path)
    if not target.exists():
        return default
    return json.loads(target.read_text(encoding="utf-8"))


def atomic_write_text(path, text):
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = pathlib.Path(str(target) + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, target)
    return target


def atomic_write_json(path, value, indent=2):
    if indent is None:
        text = canonical_json(value)
    else:
        text = json.dumps(value, ensure_ascii=False, indent=indent,
                          sort_keys=True)
    return atomic_write_text(path, text + "\n")


def parse_json_body(raw):
    """Parse an HTTP request body, returning an empty dict when blank."""
    if raw is None or raw == b"" or raw == "":
        return {}
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("request body must be a JSON object")
    return value


def json_ready(value):
    """Round trip a value through JSON so tuples become lists."""
    return json.loads(canonical_json(value))
