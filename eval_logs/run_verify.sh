#!/usr/bin/env bash
# Reproduce every recorded check locally. Pass --docker to also build the
# solve container with docker compose (needs a Docker daemon).
set -u
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
export PYTHONHASHSEED=0
export PYTHONDONTWRITEBYTECODE=1
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STATUS=0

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
  # $1 stage name, $2 log file, $3 expected: fail or pass
  (cd "$WORK/$1" && python3 -m unittest discover -s tests -v) > "$WORK/$1.out" 2>&1
  code=$?
  normalise < "$WORK/$1.out" > "eval_logs/$2"
  tail -3 "eval_logs/$2"
  if [ "$3" = fail ] && [ "$code" -eq 0 ]; then
    echo "ERROR: $1 suite unexpectedly passed"; STATUS=1
  fi
  if [ "$3" = pass ] && [ "$code" -ne 0 ]; then
    echo "ERROR: $1 suite failed with exit $code"; STATUS=1
  fi
}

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
python3 eval_logs/negative_controls.py > "$WORK/negative.out" 2>&1
code=$?
normalise < "$WORK/negative.out" > eval_logs/negative_suite.txt
cat eval_logs/negative_suite.txt
[ "$code" -ne 0 ] && STATUS=1

echo "== mutation testing =="
python3 eval_logs/mutation_runner.py > "$WORK/mutation.out" 2>&1
code=$?
normalise < "$WORK/mutation.out" > eval_logs/mutation_suite.txt
tail -2 eval_logs/mutation_suite.txt
[ "$code" -ne 0 ] && STATUS=1

echo "== milestone checkpoint replay =="
python3 eval_logs/milestone_replay.py
[ "$?" -ne 0 ] && STATUS=1

echo "== SPDX and dependency scan =="
python3 eval_logs/spdx_scan.py
[ "$?" -ne 0 ] && STATUS=1

if [ "${1:-}" = "--docker" ]; then
  echo "== docker compose build =="
  docker compose build --no-cache || STATUS=1
else
  echo "docker build not run in this environment; rerun with --docker where a daemon is available"
fi

if [ -f SHA256SUMS ]; then
  echo "== checksum manifest =="
  sha256sum -c SHA256SUMS || STATUS=1
fi

if [ "$STATUS" -eq 0 ]; then
  echo "run_verify: all checks passed"
else
  echo "run_verify: FAILURES present"
fi
exit "$STATUS"
