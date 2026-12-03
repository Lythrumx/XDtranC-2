"""Source-root and library approval gates (B3).

The Electron entry gate mirrors these rules in ``desktop/compliance.js``.  Keep
the reason codes identical so audit lines from both layers can be compared.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / 'desktop' / 'config' / 'compliance.json'


@dataclass(frozen=True)
class LibraryPolicy:
    id: str
    path: str
    approval_id: str = 'PENDING'
    approved_by: str = ''
    approved_at: str = ''
    sensitivity: str = 'unknown'
    provider_policy: str = 'approved-endpoint-only'


@dataclass(frozen=True)
class ComplianceConfig:
    schema_version: int
    allowed_source_roots: Tuple[str, ...]
    approved_libraries: Tuple[LibraryPolicy, ...]
    deny_globs: Tuple[str, ...]
    redaction: Mapping[str, Any]
    audit_log: str
    config_path: Path
    config_sha256: str


@dataclass(frozen=True)
class SourceDecision:
    allowed: bool
    reason: str
    relative: str
    source_root: str
    library_id: str
    approval_id: str


def _normalise_root(value: str) -> str:
    return str(value).replace('\\', '/').strip().strip('/')


def load_config(path: Optional[Path] = None) -> ComplianceConfig:
    """Load and validate ``compliance.json``.

    A missing or older schema fails closed instead of silently allowing uploads.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG
    raw_bytes = config_path.read_bytes()
    data = json.loads(raw_bytes.decode('utf-8'))
    version = int(data.get('schema_version') or 0)
    if version != 1:
        raise ValueError(f'unsupported compliance schema_version: {version}')
    libraries = tuple(
        LibraryPolicy(
            id=str(item.get('id') or ''),
            path=_normalise_root(item.get('path') or ''),
            approval_id=str(item.get('approval_id') or 'PENDING'),
            approved_by=str(item.get('approved_by') or ''),
            approved_at=str(item.get('approved_at') or ''),
            sensitivity=str(item.get('sensitivity') or 'unknown'),
            provider_policy=str(item.get('provider_policy') or 'approved-endpoint-only'),
        )
        for item in (data.get('approved_libraries') or ())
    )
    return ComplianceConfig(
        schema_version=version,
        allowed_source_roots=tuple(
            _normalise_root(item) for item in (data.get('allowed_source_roots') or ())
        ),
        approved_libraries=libraries,
        deny_globs=tuple(str(item) for item in (data.get('deny_globs') or ())),
        redaction=dict(data.get('redaction') or {}),
        audit_log=str(data.get('audit_log') or 'outputs/audit/source-upload.jsonl'),
        config_path=config_path,
        config_sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )


def _relative(path: str, root: str) -> Optional[str]:
    try:
        resolved = Path(path).expanduser().resolve()
        root_path = Path(root).expanduser().resolve()
        relative = resolved.relative_to(root_path)
    except (OSError, RuntimeError, ValueError):
        return None
    return relative.as_posix()


def _is_denied(relative: str, globs: Tuple[str, ...]) -> bool:
    name = relative.rsplit('/', 1)[-1]
    for pattern in globs:
        stripped = pattern.replace('**/', '')
        if (
            fnmatch.fnmatch(relative, pattern)
            or fnmatch.fnmatch(relative, stripped)
            or fnmatch.fnmatch(name, stripped)
        ):
            return True
    return False


def check_source(source: str, config: ComplianceConfig, root: str) -> SourceDecision:
    """Return whether ``source`` may be read/uploaded.

    ``root`` is the repository root; audit lines only receive the matched
    relative root label, never an absolute path.
    """
    relative = _relative(source, root)
    if not relative or relative == '.' or relative == '..' or relative.startswith('../'):
        return SourceDecision(False, 'source_outside_workspace', '', '', '', '')
    if _is_denied(relative, config.deny_globs):
        return SourceDecision(False, 'source_path_denied', relative, '', '', '')
    matched = next(
        (
            item
            for item in config.allowed_source_roots
            if relative == item or relative.startswith(item + '/')
        ),
        '',
    )
    if not matched:
        return SourceDecision(False, 'source_root_not_approved', relative, '', '', '')
    library = next(
        (
            item
            for item in config.approved_libraries
            if relative == item.path or relative.startswith(item.path + '/')
        ),
        None,
    )
    return SourceDecision(
        True,
        'ok',
        relative,
        matched,
        library.id if library else 'synthetic',
        library.approval_id if library else '',
    )


def check_library(library_id: str, config: ComplianceConfig) -> Tuple[bool, str]:
    """Library-level gate used by the future ``library.py`` adapter."""
    library = next(
        (item for item in config.approved_libraries if item.id == library_id),
        None,
    )
    if library is None:
        return False, 'library_not_approved'
    if not library.approval_id or library.approval_id.strip().upper() == 'PENDING':
        return False, 'library_approval_pending'
    return True, 'ok'
