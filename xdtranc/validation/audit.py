"""Append-only audit log with a fixed field whitelist (B3).

Never pass source code, symbols, credentials, or absolute paths to this module.
Unknown keyword arguments are dropped; absolute-path-looking values are blanked
so a caller mistake cannot leak a local directory layout into the log.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

AUDIT_FIELDS = (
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

_ABSOLUTE = re.compile(r'^(?:[A-Za-z]:[\\/]|/)')
_CODE = re.compile(r'^[A-Za-z0-9_.:-]{1,200}$')


def _text(value: Any, limit: int = 200) -> str:
    if value is None:
        return ''
    text = str(value)
    if _ABSOLUTE.match(text):
        return ''
    return text[:limit]


def _code(value: Any) -> str:
    text = '' if value is None else str(value)
    return text if _CODE.fullmatch(text) else 'invalid_reason'


def append_event(path: str, event: str, **fields: Any) -> Dict[str, Any]:
    """Append one JSONL audit record and return the written record."""
    event_text = _code(event)
    if event_text == 'invalid_reason':
        raise ValueError('invalid audit event')
    record: Dict[str, Any] = {field: '' for field in AUDIT_FIELDS}
    record['ts'] = _text(fields.get('ts') or datetime.now(timezone.utc).isoformat(timespec='seconds'))
    record['event'] = event_text
    for key in ('library_id', 'source_root', 'config_sha256', 'provider', 'approval_id', 'result'):
        record[key] = _text(fields.get(key))
    try:
        record['chunk_count'] = int(fields.get('chunk_count') or 0)
    except (TypeError, ValueError):
        record['chunk_count'] = 0
    record['reason'] = _code(fields.get('reason'))

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    return record
