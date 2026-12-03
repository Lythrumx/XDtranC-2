"""Data model for the C++/Cangjie pairing validator.

The validator only uses four states.  ``missing`` and ``blocked`` are *not*
failures: they mean "could not judge" and must never be counted as ``passed``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

STATUSES: tuple[str, ...] = ('passed', 'failed', 'missing', 'blocked')


@dataclass(frozen=True)
class CaseSpec:
    """One benchmark case, merged from ``case.json`` and an optional pair file."""

    id: str
    title: str
    level: str
    case_dir: Path
    sources: tuple[str, ...] = ()
    include_dirs: tuple[str, ...] = ()
    expected: str = ''
    argv: tuple[str, ...] = ()
    stdin: str = ''
    timeout_seconds: int = 120
    blocked_reason: str = ''

    @classmethod
    def from_metadata(
        cls,
        directory: Path,
        data: Mapping[str, Any],
        overlay: Mapping[str, Any] | None = None,
    ) -> 'CaseSpec':
        merged: dict[str, Any] = dict(data)
        if overlay:
            merged.update(overlay)
        case_id = str(merged.get('id') or Path(directory).name)
        timeout = merged.get('timeout_seconds', 120)
        try:
            timeout_value = int(timeout)
        except (TypeError, ValueError):
            timeout_value = 120
        if timeout_value <= 0:
            timeout_value = 120
        return cls(
            id=case_id,
            title=str(merged.get('title') or case_id),
            level=str(merged.get('level') or ''),
            case_dir=Path(directory),
            sources=tuple(str(item) for item in (merged.get('sources') or ())),
            include_dirs=tuple(str(item) for item in (merged.get('include_dirs') or ())),
            expected=str(merged.get('expected') or ''),
            argv=tuple(str(item) for item in (merged.get('argv') or ())),
            stdin=str(merged.get('stdin') or ''),
            timeout_seconds=timeout_value,
            blocked_reason=str(merged.get('blocked_reason') or ''),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'title': self.title,
            'level': self.level,
            'sources': list(self.sources),
            'include_dirs': list(self.include_dirs),
            'argv': list(self.argv),
            'stdin': self.stdin,
            'timeout_seconds': self.timeout_seconds,
            'blocked_reason': self.blocked_reason,
            'case_dir': str(self.case_dir),
        }


@dataclass
class CaseResult:
    """Outcome of running one case through both implementations."""

    case_id: str
    status: str
    reason: str = ''
    cpp: dict[str, Any] = field(default_factory=dict)
    cangjie: dict[str, Any] = field(default_factory=dict)
    compared: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f'unknown validation status: {self.status!r}')

    def to_dict(self) -> dict[str, Any]:
        return {
            'case_id': self.case_id,
            'status': self.status,
            'reason': self.reason,
            'cpp': self.cpp,
            'cangjie': self.cangjie,
            'compared': self.compared,
        }


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))
