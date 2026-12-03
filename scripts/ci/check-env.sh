#!/usr/bin/env bash
# B4-1: report toolchain readiness as JSON.  Exit 0 only when every key tool
# is present.  This script is intentionally dependency-free (no jq).
set -euo pipefail

json_escape() {
  printf '%s' "${1:-}" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

entries=()
missing=0

add_tool() {
  local name="$1"
  shift
  if command -v "$name" >/dev/null 2>&1; then
    local tool_path version
    tool_path="$(command -v "$name")"
    version="$("$@" 2>&1 | head -n 1 | tr -d '\r' || true)"
    entries+=("$(printf '"%s":{"found":true,"path":"%s","version":"%s"}' \
      "$name" "$(json_escape "$tool_path")" "$(json_escape "$version")")")
  else
    missing=$((missing + 1))
    entries+=("$(printf '"%s":{"found":false,"path":"","version":""}' "$name")")
  fi
}

add_tool python3 python3 --version
add_tool clang++ clang++ --version
add_tool cjpm cjpm --version
add_tool cjc cjc -v

if [ -n "${CANGJIE_HOME:-}" ] && [ -d "${CANGJIE_HOME}" ]; then
  cangjie_json="$(printf '"CANGJIE_HOME":{"found":true,"path":"%s","version":""}' \
    "$(json_escape "${CANGJIE_HOME}")")"
else
  missing=$((missing + 1))
  cangjie_json='"CANGJIE_HOME":{"found":false,"path":"","version":""}'
fi

joined=""
for entry in "${entries[@]}"; do
  if [ -n "$joined" ]; then
    joined="${joined},"
  fi
  joined="${joined}${entry}"
done

printf '{%s,%s}\n' "$joined" "$cangjie_json"
if [ "$missing" -gt 0 ]; then
  exit 1
fi
