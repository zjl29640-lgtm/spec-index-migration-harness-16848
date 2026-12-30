#!/bin/sh
# Milestone m1 checkpoint verification. Exit codes are checked
# explicitly after redirecting output to a temporary file.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$ROOT" || exit 1
TMPDIR_WORK=$(mktemp -d)
trap 'rm -rf "$TMPDIR_WORK"' EXIT INT TERM
PYTHONPATH="$ROOT/app:$ROOT/tests" python3 -B -m unittest test_normalisation test_index_build -v > "$TMPDIR_WORK/unittest.out" 2>&1
code=$?
cat "$TMPDIR_WORK/unittest.out"
if [ "$code" -ne 0 ]; then
  exit 1
fi
echo "checkpoint m1 passed"
exit 0
