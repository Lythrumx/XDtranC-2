"""Library-level source-upload gate.

This module is deliberately small: it answers whether a named benchmark
library may be uploaded, using the same compliance config as the desktop and
engine gates.  The full library-pair S1 runner remains owned by the B1/B2
workstream; this gate exists so those runners cannot invent a second policy.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from .compliance import (
    DEFAULT_CONFIG,
    ComplianceError,
    Decision,
    config_digest,
    decide,
    load_config,
    repo_root,
    resolve_path,
)


@dataclass(frozen=True)
class LibrarySpec:
    id: str
    root: Path
    cpp_driver: Path
    cj_project: Path
    cases_dir: Path
    approval_id: str = ''


def _entry(config: dict, library_id: str) -> dict | None:
    for item in config.get('approved_libraries') or []:
        if isinstance(item, dict) and str(item.get('id') or '') == library_id:
            return item
    return None


def decide_library(
    config: dict,
    root: str | Path,
    library_id: str,
    *,
    config_path: str | Path = DEFAULT_CONFIG,
    audit: bool = False,
) -> Decision:
    """Return the upload decision for ``library_id``.

    The library must be registered, its source root must pass the normal
    path/glob checks, and its approval id must not be empty or ``PENDING``.
    """
    base = Path(root).resolve()
    digest = config_digest(config_path, base)
    item = _entry(config, library_id)
    if item is None:
        return Decision(False, 'library_not_registered', library_id=library_id,
                        config_sha256=digest)
    if not item.get('path'):
        return Decision(False, 'library_path_missing', library_id=library_id,
                        config_sha256=digest)
    policy = str(item.get('provider_policy') or '')
    if policy and policy != 'approved-endpoint-only':
        return Decision(False, 'provider_policy_denied', library_id=library_id,
                        source_root=str(item['path']), provider=policy,
                        config_sha256=digest)
    if not config.get('enforced', True):
        return Decision(True, 'not_enforced', library_id=library_id,
                        source_root=str(item['path']), provider=policy,
                        approval_id=str(item.get('approval_id') or ''),
                        config_sha256=digest)
    return decide(
        config,
        base,
        resolve_path(base, item['path']),
        config_path=config_path,
        audit=audit,
        event_prefix='library',
    )


def check_library(
    library_id: str,
    *,
    root: str | Path | None = None,
    config_path: str | Path = DEFAULT_CONFIG,
    audit: bool = False,
) -> Decision:
    base = Path(root).resolve() if root is not None else repo_root()
    config = load_config(config_path, base)
    return decide_library(config, base, library_id, config_path=config_path, audit=audit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='check library upload approval')
    parser.add_argument('--library', required=True)
    parser.add_argument('--root', default=None)
    parser.add_argument('--config', default=str(DEFAULT_CONFIG))
    parser.add_argument('--audit', action='store_true')
    args = parser.parse_args(argv)
    try:
        decision = check_library(args.library, root=args.root, config_path=args.config, audit=args.audit)
    except ComplianceError as exc:
        print(json.dumps({'allowed': False, 'reason': f'compliance_error:{exc}'}, ensure_ascii=False))
        return 1
    print(json.dumps(decision.to_dict(), ensure_ascii=False))
    return 0 if decision.allowed else 1


if __name__ == '__main__':
    raise SystemExit(main())
