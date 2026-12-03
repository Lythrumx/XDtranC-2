#!/usr/bin/env bash
# B4-2: paired validation on the 20 benchmark cases plus a convert regression.
# The regression run directory is supplied by A; when it is absent we exit 2
# (missing), never fabricating a pass.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
OUT="${OUT:-outputs/benchmark/validation-fixtures-full}"
RUN_DIR="${RUN_DIR:-benchmark/fixtures/convert-full}"

if [ ! -d "$RUN_DIR" ]; then
  echo "missing: $RUN_DIR (A 线 convert-full 产物未提供)" >&2
  exit 2
fi
if [ ! -d "benchmark/cases" ]; then
  echo "missing: benchmark/cases" >&2
  exit 2
fi

"$PYTHON" -m xdtranc.validation \
  --cases benchmark/cases \
  --run "$RUN_DIR" \
  --out "$OUT" \
  "$@"
