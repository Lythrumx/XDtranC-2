#!/usr/bin/env bash
# B4-2: run a library-level S1 report when the B1/B2 adapter exists.
# Until then the script returns explicit blocked JSON instead of pretending.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
LIBRARY="${LIBRARY:-tinyxml2}"
OUT="${OUT:-outputs/validation/${LIBRARY}-s1}"

if ! "$PYTHON" -c "import xdtranc.validation.library" >/dev/null 2>&1; then
  printf '{"status":"blocked","reason":"library_module_missing","library":"%s"}\n' "$LIBRARY"
  exit 2
fi

"$PYTHON" -m xdtranc.validation.library \
  --library "$LIBRARY" \
  --out "$OUT" \
  "$@"
