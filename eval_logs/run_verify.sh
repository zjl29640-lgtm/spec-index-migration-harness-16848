#!/usr/bin/env bash
# Reproduce every recorded offline check locally.
# Usage: bash eval_logs/run_verify.sh [--write-evidence] [--docker]
# Evidence logs go to a temporary directory unless --write-evidence is
# given, so a plain run never dirties the checksum manifest.
set -u
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
export PYTHONHASHSEED=0
export PYTHONDONTWRITEBYTECODE=1
unset PGHOST REDIS_HOST REQUIRE_LIVE_INFRA
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STATUS=0
WRITE_EVIDENCE=0
RUN_DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --write-evidence) WRITE_EVIDENCE=1 ;;
    --docker) RUN_DOCKER=1 ;;
  esac
done
EVIDENCE="$WORK/evidence"
mkdir -p "$EVIDENCE"

normalise() {
  sed -E -e "s|$WORK|<tmp>|g" -e "s|$ROOT|<repo>|g" \
         -e 's/Ran ([0-9]+) tests in [0-9.]+s/Ran \1 tests/' \
         -e 's/ in [0-9.]+s$//'
}

stage_copy() {
  mkdir -p "$WORK/$1"
  tar --exclude=.git --exclude=__pycache__ --exclude='*.pyc' -cf - . | (cd "$WORK/$1" && tar -xf -)
}

run_suite() {
  (cd "$WORK/$1" && python3 -B -m unittest discover -s tests -v) > "$WORK/$1.out" 2>&1
  code=$?
  { echo "stage: $1 expected: $3"; normalise < "$WORK/$1.out"; } > "$EVIDENCE/$2"
  tail -3 "$EVIDENCE/$2"
  if [ "$3" = fail ] && [ "$code" -eq 0 ]; then
    echo "ERROR: $1 suite unexpectedly passed"; STATUS=1
  fi
  if [ "$3" = pass ] && [ "$code" -ne 0 ]; then
    echo "ERROR: $1 suite failed with exit $code"; STATUS=1
  fi
}

echo "== patch applicability =="
git apply --check solution/reference.patch || STATUS=1
git apply --check solution/alt_impl.patch || STATUS=1
python3 -B - <<'PY' || STATUS=1
import difflib, pathlib
ref = pathlib.Path("solution/reference.patch").read_text()
alt = pathlib.Path("solution/alt_impl.patch").read_text()
ratio = difflib.SequenceMatcher(None, ref, alt).ratio()
print("patch similarity: %.4f" % ratio)
raise SystemExit(0 if ratio < 0.45 else 1)
PY

echo "== unmodified baseline must fail =="
stage_copy nop
run_suite nop unmodified_fail.txt fail

echo "== reference solution must pass =="
stage_copy reference
(cd "$WORK/reference" && bash solution/solve.sh)
run_suite reference patched_pass.txt pass

echo "== alternative implementation must pass =="
stage_copy alt
(cd "$WORK/alt" && patch -p1 --silent < solution/alt_impl.patch)
run_suite alt alt_impl_pass.txt pass

echo "== negative controls must be rejected =="
python3 -B eval_logs/negative_controls.py > "$WORK/negative.out" 2>&1
code=$?
normalise < "$WORK/negative.out" > "$EVIDENCE/negative_suite.txt"
cat "$EVIDENCE/negative_suite.txt"
[ "$code" -ne 0 ] && STATUS=1

echo "== mutation testing =="
MUTATION_OUT="$EVIDENCE/mutation_report.json" python3 -B eval_logs/mutation_runner.py > "$WORK/mutation.out" 2>&1
code=$?
normalise < "$WORK/mutation.out" > "$EVIDENCE/mutation_suite.txt"
tail -2 "$EVIDENCE/mutation_suite.txt"
[ "$code" -ne 0 ] && STATUS=1

echo "== milestone checkpoint replay =="
python3 -B eval_logs/milestone_replay.py --out-dir "$EVIDENCE"
[ "$?" -ne 0 ] && STATUS=1

echo "== call graph, size and duplication audit =="
python3 -B eval_logs/callgraph_check.py
[ "$?" -ne 0 ] && STATUS=1

echo "== SPDX and dependency scan =="
python3 -B eval_logs/spdx_scan.py --out-dir "$WORK/spdx"
[ "$?" -ne 0 ] && STATUS=1
cmp -s "$WORK/spdx/spdx_inventory.json" spdx_inventory.json || {
  echo "ERROR: spdx_inventory.json is stale"; STATUS=1; }

if [ "$RUN_DOCKER" -eq 1 ]; then
  echo "== docker compose live verification =="
  docker compose run --rm verify || STATUS=1
else
  echo "docker live verification not run here; run docker compose run --rm verify where a daemon is available"
fi

if [ "$WRITE_EVIDENCE" -eq 1 ]; then
  cp "$EVIDENCE"/*.txt "$EVIDENCE"/*.json eval_logs/
  echo "evidence logs written to eval_logs/"
fi

if [ -f SHA256SUMS ] && [ "$WRITE_EVIDENCE" -eq 0 ]; then
  echo "== checksum manifest =="
  sha256sum -c SHA256SUMS > "$WORK/sha.out" 2>&1
  code=$?
  tail -2 "$WORK/sha.out"
  [ "$code" -ne 0 ] && STATUS=1
fi

if [ "$STATUS" -eq 0 ]; then
  echo "run_verify: all checks passed"
else
  echo "run_verify: FAILURES present"
fi
exit "$STATUS"
