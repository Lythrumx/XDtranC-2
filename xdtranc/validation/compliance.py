"""Source-upload compliance gate.

Single authoritative answer to "may this directory be sent to a model
provider?".  The desktop entry point, the library-level S1 runner and any
future caller shell out to this module so the rule cannot drift between
entry points.

Design notes
------------
* Fail closed: a missing, unreadable or invalid config denies the upload.
* Paths are compared after ``resolve()`` plus ``os.path.normcase`` so that
  ``..`` traversal and Windows case differences cannot slip through.
* Audit records never contain source text, symbol names or absolute paths.
* Exempt roots exist for already-produced artefacts (``outputs/``) and
  synthetic benchmark inputs (``benchmark/``).  Copying an original library
  into an exempt root is a policy violation, not a supported bypass.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from .audit import append_event

PENDING = 'PENDING'
DEFAULT_CONFIG = Path('desktop') / 'config' / 'compliance.json'
DEFAULT_AUDIT = Path('outputs') / 'audit' / 'source-upload.jsonl'
SCAN_LIMIT = 2000
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', 'build', 'dist', '.venv', 'venv'}


class ComplianceError(RuntimeError):
    """Raised when the config cannot be read or a decision cannot be recorded."""


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    library_id: str = ''
    source_root: str = ''
    exempt: str = ''
    provider: str = ''
    approval_id: str = ''
    config_sha256: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_path(root: str | Path, value: str | Path) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = Path(root) / path
    return path.resolve()


def is_inside(child: str | Path, parent: str | Path) -> bool:
    c = os.path.normcase(str(Path(child)))
    p = os.path.normcase(str(Path(parent)))
    return c == p or c.startswith(p + os.sep)


def match_root(path: Path, roots: list[Path]) -> Path | None:
    """Return the most specific root containing ``path``."""
    best: Path | None = None
    for root in roots:
        if is_inside(path, root):
            if best is None or len(str(root)) > len(str(best)):
                best = root
    return best


def load_config(config_path: str | Path, root: str | Path) -> dict:
    path = resolve_path(root, config_path)
    if not path.is_file():
        raise ComplianceError(f'compliance config missing: {path.name}')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ComplianceError(f'invalid compliance config: {exc}') from exc
    if not isinstance(data, dict):
        raise ComplianceError('compliance config must be a JSON object')
    if data.get('schema_version') != 1:
        raise ComplianceError('unsupported compliance schema_version')
    return data


def config_digest(config_path: str | Path, root: str | Path) -> str:
    path = resolve_path(root, config_path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _display(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _pattern_matches(name: str, rel: str, pattern: str) -> bool:
    candidate = pattern.replace('\\', '/')
    if fnmatch.fnmatchcase(rel, candidate) or fnmatch.fnmatchcase(name, candidate):
        return True
    if candidate.startswith('**/'):
        tail = candidate[3:]
        return fnmatch.fnmatchcase(name, tail) or fnmatch.fnmatchcase(rel, tail)
    return False


def scan_denied(source: Path, patterns: list[str], *, limit: int = SCAN_LIMIT) -> str | None:
    """Return the first relative path matching a deny pattern, if any."""
    if not patterns:
        return None
    seen = 0
    for base, dirs, files in os.walk(source):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        for name in files:
            seen += 1
            if seen > limit:
                return None
            rel = os.path.relpath(os.path.join(base, name), source).replace(os.sep, '/')
            for pattern in patterns:
                if _pattern_matches(name, rel, pattern):
                    return rel
    return None


def _audit_target(config: dict, root: Path) -> Path:
    raw = config.get('audit_log') or str(DEFAULT_AUDIT)
    return resolve_path(root, raw)


def _finish(
    decision: Decision,
    config: dict,
    root: Path,
    *,
    audit: bool,
    event_prefix: str,
) -> Decision:
    if audit:
        event = f'{event_prefix}_{"allowed" if decision.allowed else "denied"}'
        try:
            append_event(
                _audit_target(config, root),
                event,
                library_id=decision.library_id,
                source_root=decision.source_root,
                chunk_count=None,
                config_sha256=decision.config_sha256,
                provider=decision.provider,
                approval_id=decision.approval_id,
                result='allowed' if decision.allowed else 'denied',
                reason=decision.reason,
            )
        except OSError as exc:
            raise ComplianceError(f'audit_write_failed: {exc}') from exc
    return decision


def _library_for(config: dict, root: Path, approved_root: Path) -> dict | None:
    for entry in config.get('approved_libraries') or []:
        if not isinstance(entry, dict) or not entry.get('path'):
            continue
        if is_inside(resolve_path(root, entry['path']), approved_root) and is_inside(
            approved_root, resolve_path(root, entry['path'])
        ):
            return entry
    return None


def decide(
    config: dict,
    root: str | Path,
    source: str | Path,
    *,
    config_path: str | Path = DEFAULT_CONFIG,
    audit: bool = False,
    event_prefix: str = 'upload',
) -> Decision:
    base = Path(root).resolve()
    digest = config_digest(config_path, base)
    source_path = resolve_path(base, source)
    root_label = _display(base, source_path)

    if not config.get('enforced', True):
        return _finish(
            Decision(True, 'not_enforced', source_root=root_label, config_sha256=digest),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    if not source_path.is_dir():
        return _finish(
            Decision(False, 'source_missing', source_root=root_label, config_sha256=digest),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    denied = scan_denied(source_path, list(config.get('deny_globs') or []))
    if denied:
        return _finish(
            Decision(False, f'denied_pattern:{denied}', source_root=root_label, config_sha256=digest),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    exempt_roots = [resolve_path(base, item) for item in config.get('exempt_roots') or []]
    exempt = match_root(source_path, exempt_roots)
    if exempt is not None:
        return _finish(
            Decision(
                True,
                'exempt_artifact',
                source_root=root_label,
                exempt=_display(base, exempt),
                config_sha256=digest,
            ),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    allowed_roots = [resolve_path(base, item) for item in config.get('allowed_source_roots') or []]
    approved_root = match_root(source_path, allowed_roots)
    if approved_root is None:
        return _finish(
            Decision(False, 'source_root_not_allowed', source_root=root_label, config_sha256=digest),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    library = _library_for(config, base, approved_root)
    if library is None:
        return _finish(
            Decision(False, 'library_not_registered', source_root=root_label, config_sha256=digest),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    library_id = str(library.get('id') or '')
    approval_id = str(library.get('approval_id') or '').strip()
    provider = str(library.get('provider_policy') or '')
    if not approval_id or approval_id.upper() == PENDING:
        return _finish(
            Decision(
                False,
                'approval_pending',
                library_id=library_id,
                source_root=root_label,
                provider=provider,
                approval_id=approval_id,
                config_sha256=digest,
            ),
            config, base, audit=audit, event_prefix=event_prefix,
        )

    return _finish(
        Decision(
            True,
            'approved',
            library_id=library_id,
            source_root=root_label,
            provider=provider,
            approval_id=approval_id,
            config_sha256=digest,
        ),
        config, base, audit=audit, event_prefix=event_prefix,
    )


def check_source(
    source: str | Path,
    *,
    root: str | Path | None = None,
    config_path: str | Path | None = None,
    audit: bool = False,
) -> Decision:
    base = Path(root).resolve() if root else repo_root()
    config_file = Path(config_path) if config_path else base / DEFAULT_CONFIG
    config = load_config(config_file, base)
    return decide(
        config,
        base,
        source,
        config_path=config_file,
        audit=audit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='XDtranC source-upload compliance gate')
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check-source', help='decide whether a source directory may be uploaded')
    check.add_argument('--path', required=True)
    check.add_argument('--root', default=None)
    check.add_argument('--config', default=None)
    check.add_argument('--audit', action='store_true')
    args = parser.parse_args(argv)

    try:
        decision = check_source(
            args.path,
            root=args.root,
            config_path=args.config,
            audit=args.audit,
        )
    except ComplianceError as exc:
        print(json.dumps({'allowed': False, 'reason': 'config_error', 'detail': str(exc)}, ensure_ascii=False))
        return 2

    print(json.dumps(decision.to_dict(), ensure_ascii=False))
    return 0 if decision.allowed else 3


if __name__ == '__main__':
    raise SystemExit(main())
