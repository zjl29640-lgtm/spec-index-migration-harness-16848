#!/usr/bin/env python3
"""Apply partial shortcut variants and confirm the suite rejects each."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = "app/search_migration"

CONTROLS = [
    ("empty_index_shortcut", "indexer.py",
     "    records = {}\n",
     "    return {'version': 2, 'documents': {}, 'idf': {},"
     " 'shards': [[] for _ in range(cfg['shard_count'])],"
     " 'manifest': {'input_count': len(rows), 'indexed_count': 0,"
     " 'dropped': dropped, 'shard_counts': [0] * cfg['shard_count'],"
     " 'checksum': '0' * 64}}\n    records = {}\n"),
    ("popularity_only_ranking", "ranking.py",
     "        text_score = 0.0\n",
     "        text_score = 0.0\n        weighted = {}\n"),
    ("keep_deleted_rows", "documents.py",
     '        if row.get("deleted"):\n',
     '        if False and row.get("deleted"):\n'),
    ("ignore_category_filter", "ranking.py",
     '        if category is not None and record.get("category") != category:\n',
     '        if False and category is not None and record.get("category") != category:\n'),
    ("skip_checkpoint_resume", "migration.py",
     '    if saved.get("input_sha256") == digest and not saved.get("complete"):\n',
     '    if False and saved.get("input_sha256") == digest and not saved.get("complete"):\n'),
]


def prepare(destination):
    shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc"))
    subprocess.run(["patch", "-p1", "--silent", "-i", "solution/reference.patch"],
                   cwd=destination, check=True)


def main():
    failures = 0
    env = dict(os.environ)
    env.update({"PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
    for key in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp:
        for name, filename, needle, replacement in CONTROLS:
            work = pathlib.Path(tmp) / name
            prepare(work)
            target = work / PKG / filename
            source = target.read_text(encoding="utf-8")
            if needle not in source:
                print("%s: anchor missing, control invalid" % name)
                failures += 1
                continue
            target.write_text(source.replace(needle, replacement, 1),
                              encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                cwd=work, capture_output=True, text=True, env=env)
            tail = [line for line in run.stderr.splitlines()
                    if line.startswith(("Ran ", "OK", "FAILED"))]
            verdict = "rejected" if run.returncode != 0 else "ACCEPTED (bad)"
            if run.returncode == 0:
                failures += 1
            print("%s: %s exit=%d | %s" % (name, verdict, run.returncode,
                                           " | ".join(tail)))
    print("negative controls: %d/%d rejected" % (len(CONTROLS) - failures,
                                                 len(CONTROLS)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
