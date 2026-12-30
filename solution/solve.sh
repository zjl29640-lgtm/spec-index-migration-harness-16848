#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
if grep -q "expand_term_weights" app/search_migration/synonyms.py; then
  echo "reference solution already applied"
  exit 0
fi
if git apply --check solution/reference.patch 2>/dev/null; then
  git apply solution/reference.patch
else
  patch -p1 < solution/reference.patch
fi
echo "reference solution applied"
