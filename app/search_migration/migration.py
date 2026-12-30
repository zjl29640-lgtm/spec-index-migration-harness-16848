"""Checkpointed file migration and rollback helpers."""

from __future__ import annotations

import pathlib
import shutil

from .indexer import build_index
from .serialization import atomic_write_json, fingerprint, load_json


def migrate_file(input_path, output_path, checkpoint_path, config=None,
                 synonyms=None, batch_size=25, fail_after_batches=None):
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    rows = load_json(input_path)
    if not isinstance(rows, list):
        raise ValueError("migration input must be a JSON list")
    index = build_index(rows, config=config, synonyms=synonyms)
    atomic_write_json(checkpoint_path, {
        "processed": len(rows),
        "complete": True,
        "input_sha256": fingerprint(rows),
    })
    atomic_write_json(output_path, index)
    return index["manifest"]


def rollback(output_path):
    backup = pathlib.Path(str(output_path) + ".bak")
    if not backup.exists():
        return False
    shutil.copyfile(backup, output_path)
    return True
