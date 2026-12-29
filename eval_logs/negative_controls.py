#!/usr/bin/env python3
"""Apply partial or cheating variants and confirm the suite rejects each."""

import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]

CONTROLS = [
    ("empty_index_shortcut",
     "    documents_out = {}\n",
     "    return {'version': 2, 'documents': {}, 'idf': {}, 'shards': [[] for _ in range(shard_count)], 'manifest': {'input_count': len(rows), 'indexed_count': 0, 'dropped': dropped, 'shard_counts': [0] * shard_count, 'checksum': '0' * 64}}\n    documents_out = {}\n"),
    ("popularity_only_ranking",
     "        text_score = 0.0\n",
     "        text_score = 0.0\n        weights = {}\n"),
    ("keep_deleted_rows",
     "        if row.get(\"deleted\"):\n",
     "        if False and row.get(\"deleted\"):\n"),
    ("ignore_category_filter",
     "        if category is not None and record.get(\"category\") != category:\n",
     "        if False and category is not None and record.get(\"category\") != category:\n"),
    ("skip_checkpoint_resume",
     "        if saved.get(\"input_sha256\") == fingerprint and not saved.get(\"complete\"):\n",
     "        if False and saved.get(\"input_sha256\") == fingerprint and not saved.get(\"complete\"):\n"),
]


def prepare(destination):
    shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc"))
    subprocess.run(["patch", "-p1", "--silent", "-i", "solution/reference.patch"],
                   cwd=destination, check=True)


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, needle, replacement in CONTROLS:
            work = pathlib.Path(tmp) / name
            prepare(work)
            target = work / "app/search_migration/migrate.py"
            source = target.read_text(encoding="utf-8")
            if needle not in source:
                print(f"{name}: anchor missing, control invalid")
                failures += 1
                continue
            target.write_text(source.replace(needle, replacement, 1), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                cwd=work, capture_output=True, text=True,
                env={"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
            tail = [line for line in run.stderr.splitlines() if line.startswith(("Ran ", "OK", "FAILED"))]
            verdict = "rejected" if run.returncode != 0 else "ACCEPTED (bad)"
            if run.returncode == 0:
                failures += 1
            print(f"{name}: {verdict} exit={run.returncode} {' | '.join(tail)}")
    print(f"negative controls: {len(CONTROLS) - failures}/{len(CONTROLS)} rejected")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
