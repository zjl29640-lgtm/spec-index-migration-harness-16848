#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
if [ "${ALT:-0}" = "1" ]; then
  patch_file="solution/alt_impl.patch"
  marker_file="app/search_migration/ranking.py"
  marker="_query_weights"
  label="alternative solution"
else
  patch_file="solution/reference.patch"
  marker_file="app/search_migration/synonyms.py"
  marker="expand_term_weights"
  label="reference solution"
fi
if grep -q "$marker" "$marker_file"; then
  echo "$label already applied"
  exit 0
fi
if git apply --check "$patch_file" 2>/dev/null; then
  git apply "$patch_file"
else
  patch -p1 < "$patch_file"
fi
echo "$label applied"
