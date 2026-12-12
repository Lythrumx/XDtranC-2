"""Append-only compliance audit trail.

Every record has a fixed field set. Unknown fields are dropped so a caller
cannot accidentally persist source text, absolute user paths or credentials
into the audit log.

The audit trail is deliberately *not* a general log: it answers "was this
source directory allowed to leave the machine, and under which approval".
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

FIELDS = (
    'ts',
    'event',
    'library_id',
    'source_root',
    'chunk_count',
    'config_sha256',
    'provider',
    'approval_id',
    'result',
    'reason',
)

_LIMITS = {
    'event': 48,
    'library_id': 64,
    'source_root': 200,
    'config_sha256': 64,
    'provider': 64,
    'approval_id': 128,
    'result': 32,
    'reason': 300,
}


def _clean(value: object, limit: int) -> str:
    text = '' if value is None else str(value)
    text = text.replace('\r', ' ').replace('\n', ' ').strip()
    return text[:limit]


def _relative_root(value: object) -> str:
    text = _clean(value, _LIMITS['source_root']).replace('\\', '/')
    if not text:
        return ''
    # Absolute paths never belong in an audit record: keep only the leaf.
    if text.startswith('/') or (len(text) > 1 and text[1] == ':'):
        text = text.rsplit('/', 1)[-1]
    return text


def _chunk_count(value: object) -> int | None:
    if value is None or value == '':
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def build_record(event: str, **fields: object) -> dict:
    record = {
        'ts': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'event': _clean(event, _LIMITS['event']),
    }
    for name in FIELDS[1:]:
        if name not in fields:
            continue
        if name == 'chunk_count':
            record[name] = _chunk_count(fields[name])
        elif name == 'source_root':
            record[name] = _relative_root(fields[name])
        else:
            record[name] = _clean(fields[name], _LIMITS[name])
    return record


def append_event(path: str | Path, event: str, **fields: object) -> dict:
    """Append one audit record and return the exact dict written."""
    record = build_record(event, **fields)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('a', encoding='utf-8', newline='\n') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    return record


def read_events(path: str | Path) -> list[dict]:
    target = Path(path)
    if not target.is_file():
        return []
    return [
        json.loads(line)
        for line in target.read_text(encoding='utf-8').splitlines()
        if line.strip()
    ]
