#!/usr/bin/env python3
"""Preflight gate before any provider conversion.

Validates that the library has an explicit, non-revoked approval record and
that the conversion config does not exceed the approved scope. It never reads
source files, never calls the network, and never prints credentials.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SECRET_KEY_NAMES = {"api_key", "apikey", "token", "secret", "password"}
SECRET_VALUE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")
ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")
ALLOWED_UPLOAD_KINDS = {"public-source-dev"}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def add(checks: list, name: str, ok: bool, reason: str = "") -> None:
    checks.append({"name": name, "ok": bool(ok), "reason": reason})


def contains_secret(value) -> bool:
    if isinstance(value, str):
        return bool(SECRET_VALUE.search(value))
    if isinstance(value, dict):
        return any(contains_secret(v) for v in value.values())
    if isinstance(value, list):
        return any(contains_secret(v) for v in value)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate conversion approval before provider calls.")
    parser.add_argument("--config", default="benchmark/config.tinyxml2.json")
    parser.add_argument("--root", default=None, help="Repository root; defaults to the parent of scripts/.")
    args = parser.parse_args()

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (Path.cwd() / config_path).resolve()

    checks: list = []

    if not config_path.is_file():
        add(checks, "config_exists", False, "config_file_missing")
        return fail(checks, "config_file_missing")

    try:
        config = load_json(config_path)
    except (OSError, json.JSONDecodeError) as exc:
        add(checks, "config_parse", False, type(exc).__name__)
        return fail(checks, "config_parse_error")

    add(checks, "config_parse", True)

    library_id = config.get("library_id")
    approval_id = config.get("approval_id")
    approval_ref = config.get("approval_ref")
    add(checks, "config_library_id", bool(library_id), "missing_library_id" if not library_id else "")
    add(checks, "config_approval_id", bool(approval_id), "missing_approval_id" if not approval_id else "")
    add(checks, "config_approval_ref", bool(approval_ref), "missing_approval_ref" if not approval_ref else "")
    if not (library_id and approval_id and approval_ref):
        return fail(checks, "incomplete_config")

    approval_path = Path(approval_ref)
    if not approval_path.is_absolute():
        approval_path = (root / approval_path).resolve()
    if not approval_path.is_file():
        add(checks, "approval_exists", False, "approval_file_missing")
        return fail(checks, "approval_file_missing")

    try:
        approval = load_json(approval_path)
    except (OSError, json.JSONDecodeError) as exc:
        add(checks, "approval_parse", False, type(exc).__name__)
        return fail(checks, "approval_parse_error")
    add(checks, "approval_parse", True)

    add(checks, "approval_not_revoked", approval.get("revoked") is False)
    add(checks, "approval_kind", approval.get("approval_kind") in ALLOWED_UPLOAD_KINDS,
        "" if approval.get("approval_kind") in ALLOWED_UPLOAD_KINDS else "unsupported_approval_kind")
    add(checks, "approval_library_match", approval.get("library_id") == library_id)
    add(checks, "approval_id_match", approval.get("approval_id") == approval_id)
    add(checks, "formal_acceptance_false", approval.get("formal_acceptance") is False)
    add(checks, "excluded_from_five_libraries", approval.get("excluded_from_five_libraries") is True)
    add(checks, "approved_by_recorded", bool(approval.get("approved_by")))

    local_path = approval.get("local_path", "")
    local = (root / local_path).resolve() if local_path else None
    inside = bool(local) and (local == root or root in local.parents)
    add(checks, "local_path_inside_repo", inside, "" if inside else "path_escape_or_missing")
    add(checks, "local_path_exists", bool(local) and local.is_dir())
    add(checks, "local_path_not_symlink", bool(local) and not local.is_symlink())

    if config.get("approve_source_upload") is True:
        scope = approval.get("scope") or []
        add(checks, "scope_allows_provider_convert", "provider-convert" in scope)
        expected = (approval.get("provider") or {}).get("endpoint")
        actual = config.get("endpoint")
        add(checks, "provider_endpoint_match", bool(expected) and expected == actual,
            "" if expected and expected == actual else "provider_endpoint_mismatch")

    key_fields = [k for k in config if str(k).lower() in SECRET_KEY_NAMES]
    add(checks, "no_inline_secret_fields", not key_fields, ",".join(key_fields))
    add(checks, "no_secret_values", not contains_secret(config))
    env_name = config.get("api_key_env", "")
    add(checks, "api_key_env_is_name", bool(env_name) and bool(ENV_NAME.match(str(env_name))),
        "" if env_name and ENV_NAME.match(str(env_name)) else "api_key_env_must_be_env_name")

    failed = [c for c in checks if not c["ok"]]
    if failed:
        return fail(checks, failed[0]["reason"] or failed[0]["name"])

    print(json.dumps({
        "ok": True,
        "library_id": library_id,
        "approval_id": approval_id,
        "approval_kind": approval.get("approval_kind"),
        "approved_by": approval.get("approved_by"),
        "endpoint": config.get("endpoint"),
        "formal_acceptance": False,
        "checks": len(checks),
    }, ensure_ascii=True, indent=2))
    return 0


def fail(checks: list, reason: str) -> int:
    print(json.dumps({
        "ok": False,
        "reason": reason,
        "failed": [c for c in checks if not c["ok"]],
        "checks": checks,
    }, ensure_ascii=True, indent=2))
    return 2


if __name__ == "__main__":
    sys.exit(main())
