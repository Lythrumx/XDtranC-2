"""Data models shared by the validation pipeline.

Four status values are frozen by the acceptance contract:

* ``passed``  - the Cangjie program actually ran and matched C++ behaviour
* ``failed``  - the Cangjie program actually ran and differed
* ``missing`` - no pairing definition or no generated target to run
* ``blocked`` - tool missing, timeout or build interruption; not decidable

Only ``passed`` and ``failed`` enter the failure-rate denominator.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

PASSED = 'passed'
FAILED = 'failed'
MISSING = 'missing'
BLOCKED = 'blocked'
STATUSES = (PASSED, FAILED, MISSING, BLOCKED)
COUNTED_STATUSES = (PASSED, FAILED)

# Stable machine-readable reason codes.  Reports aggregate on these codes so
# wording changes do not break trend comparisons.
REASON_MISSING_CASE_JSON = 'missing_case_json'
REASON_MISSING_TARGET = 'missing_target'
REASON_INCOMPLETE_TARGET = 'incomplete_target'
REASON_BLOCKED_BY_SPEC = 'blocked_by_spec'
REASON_TOOL_MISSING = 'tool_missing'
REASON_CPP_COMPILE_FAILED = 'cpp_compile_failed'
REASON_CPP_COMPILE_TIMEOUT = 'cpp_compile_timeout'
REASON_CPP_BASELINE_MISMATCH = 'cpp_baseline_mismatch'
REASON_CPP_BASELINE_EXIT = 'cpp_baseline_nonzero_exit'
REASON_CPP_TIMEOUT = 'cpp_timeout'
REASON_CPP_EXEC_ERROR = 'cpp_exec_error'
REASON_CANGJIE_BUILD_FAILED = 'cangjie_build_failed'
REASON_CANGJIE_TIMEOUT = 'cangjie_timeout'
REASON_CANGJIE_EXEC_ERROR = 'cangjie_exec_error'
REASON_CANGJIE_RUN_FAILED = 'cangjie_run_failed'
REASON_OUTPUT_MISMATCH = 'output_mismatch'
REASON_EXIT_MISMATCH = 'exit_code_mismatch'
REASON_OUTPUT_AND_EXIT_MISMATCH = 'output_and_exit_code_mismatch'

REASON_LABELS = {
    REASON_MISSING_CASE_JSON: '缺少 case.json',
    REASON_MISSING_TARGET: '缺少生成产物 target',
    REASON_INCOMPLETE_TARGET: '生成产物不完整（缺 cjpm.toml 或 .cj）',
    REASON_BLOCKED_BY_SPEC: '用例声明为无法判定',
    REASON_TOOL_MISSING: '工具链缺失',
    REASON_CPP_COMPILE_FAILED: 'C++ 基线编译失败',
    REASON_CPP_COMPILE_TIMEOUT: 'C++ 基线编译超时',
    REASON_CPP_BASELINE_MISMATCH: 'C++ 基线与 case.json 期望不一致',
    REASON_CPP_BASELINE_EXIT: 'C++ 基线非零退出',
    REASON_CPP_TIMEOUT: 'C++ 基线运行超时',
    REASON_CPP_EXEC_ERROR: 'C++ 基线执行错误',
    REASON_CANGJIE_BUILD_FAILED: '仓颉构建失败',
    REASON_CANGJIE_TIMEOUT: '仓颉运行超时',
    REASON_CANGJIE_EXEC_ERROR: '仓颉执行错误',
    REASON_CANGJIE_RUN_FAILED: '仓颉进程非零退出且无输出，无法判定',
    REASON_OUTPUT_MISMATCH: 'stdout 不一致',
    REASON_EXIT_MISMATCH: '退出码不一致',
    REASON_OUTPUT_AND_EXIT_MISMATCH: 'stdout 与退出码均不一致',
}


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    raise TypeError('expected a string or list, got %r' % (value,))


def _as_positive_seconds(value: Any, default: float = 120.0) -> float:
    if value is None or value == '':
        return float(default)
    seconds = float(value)
    if seconds <= 0:
        raise ValueError('timeout_seconds must be positive')
    return seconds


@dataclass
class CommandResult:
    """One executed command, captured for the report."""

    argv: List[str]
    cwd: str
    exit_code: Optional[int] = None
    stdout: str = ''
    stderr: str = ''
    timed_out: bool = False
    error: str = ''
    duration_seconds: float = 0.0

    @property
    def ran(self) -> bool:
        """True only when the process really started and exited."""
        return (
            self.exit_code is not None
            and not self.timed_out
            and not self.error
        )

    def to_dict(self, stdout_limit: int = 4000, stderr_limit: int = 2000) -> Dict[str, Any]:
        return {
            'argv': list(self.argv),
            'cwd': self.cwd,
            'exit_code': self.exit_code,
            'timed_out': self.timed_out,
            'error': self.error,
            'duration_seconds': self.duration_seconds,
            'stdout': self.stdout[:stdout_limit],
            'stdout_length': len(self.stdout),
            'stdout_truncated': len(self.stdout) > stdout_limit,
            'stdout_sha256': hashlib.sha256(self.stdout.encode('utf-8')).hexdigest()[:12],
            'stderr': self.stderr[:stderr_limit],
            'stderr_length': len(self.stderr),
            'stderr_truncated': len(self.stderr) > stderr_limit,
        }


@dataclass
class CaseSpec:
    """A benchmark case plus optional pairing overrides.

    ``case.json`` keeps its frozen field names.  A file under
    ``benchmark/pairs/<id>.json`` may add ``stdin``, ``argv``,
    ``timeout_seconds`` and ``blocked_reason`` without touching case.json.
    """

    case_id: str
    title: str = ''
    level: str = ''
    features: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    include_dirs: List[str] = field(default_factory=list)
    expected: str = ''
    argv: List[str] = field(default_factory=list)
    stdin: str = ''
    timeout_seconds: float = 120.0
    blocked_reason: str = ''
    notes: str = ''
    case_dir: Optional[Path] = None
    pair_path: Optional[Path] = None
    missing_reason: str = ''

    @classmethod
    def from_dict(cls, data: Dict[str, Any], case_dir: Optional[Path] = None) -> 'CaseSpec':
        case_id = str(data.get('id') or (case_dir.name if case_dir else ''))
        if not case_id:
            raise ValueError('case.json 缺少 id')
        return cls(
            case_id=case_id,
            title=str(data.get('title') or ''),
            level=str(data.get('level') or ''),
            features=_as_list(data.get('features')),
            sources=_as_list(data.get('sources')),
            include_dirs=_as_list(data.get('include_dirs')),
            expected=str(data.get('expected') or ''),
            argv=_as_list(data.get('argv')),
            stdin=str(data.get('stdin') or ''),
            timeout_seconds=_as_positive_seconds(data.get('timeout_seconds')),
            blocked_reason=str(data.get('blocked_reason') or ''),
            notes=str(data.get('notes') or ''),
            case_dir=case_dir,
        )

    @classmethod
    def load(cls, case_json: Path) -> 'CaseSpec':
        case_json = Path(case_json)
        data = json.loads(case_json.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('%s 必须是 JSON 对象' % case_json)
        return cls.from_dict(data, case_json.parent)

    def apply_pair(self, pair: Dict[str, Any], pair_path: Optional[Path] = None) -> None:
        if not isinstance(pair, dict):
            raise ValueError('%s 必须是 JSON 对象' % pair_path)
        declared = pair.get('id')
        if declared is not None and str(declared) != self.case_id:
            raise ValueError(
                'pair id %r 与 case id %r 不一致: %s'
                % (declared, self.case_id, pair_path)
            )
        if 'stdin' in pair:
            value = pair.get('stdin')
            self.stdin = '' if value is None else str(value)
        if 'argv' in pair:
            self.argv = _as_list(pair.get('argv'))
        if 'timeout_seconds' in pair:
            self.timeout_seconds = _as_positive_seconds(pair.get('timeout_seconds'))
        if 'blocked_reason' in pair:
            self.blocked_reason = str(pair.get('blocked_reason') or '')
        if 'notes' in pair:
            self.notes = str(pair.get('notes') or '')
        self.pair_path = pair_path

    def to_dict(self) -> Dict[str, Any]:
        return {
            'case_id': self.case_id,
            'title': self.title,
            'level': self.level,
            'features': list(self.features),
            'sources': list(self.sources),
            'include_dirs': list(self.include_dirs),
            'expected': self.expected,
            'argv': list(self.argv),
            'stdin': self.stdin,
            'timeout_seconds': self.timeout_seconds,
            'blocked_reason': self.blocked_reason,
            'notes': self.notes,
            'case_dir': str(self.case_dir) if self.case_dir else None,
            'pair_path': str(self.pair_path) if self.pair_path else None,
            'missing_reason': self.missing_reason,
        }


@dataclass
class CaseResult:
    """Final four-state result for one case."""

    case_id: str
    status: str
    reason_code: str = ''
    reason: str = ''
    cpp: Optional[CommandResult] = None
    cangjie: Optional[CommandResult] = None
    compared: Dict[str, Any] = field(default_factory=dict)
    spec: Optional[CaseSpec] = None

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError('unknown validation status: %r' % (self.status,))

    @property
    def reason_label(self) -> str:
        if self.reason:
            return self.reason
        return REASON_LABELS.get(self.reason_code, self.reason_code or self.status)

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            'case_id': self.case_id,
            'status': self.status,
            'reason_code': self.reason_code,
            'reason': self.reason or REASON_LABELS.get(self.reason_code, ''),
            'compared': dict(self.compared),
            'cpp': self.cpp.to_dict() if self.cpp else None,
            'cangjie': self.cangjie.to_dict() if self.cangjie else None,
        }
        if self.spec is not None:
            payload['spec'] = {
                'title': self.spec.title,
                'level': self.spec.level,
                'argv': list(self.spec.argv),
                'stdin': self.spec.stdin,
                'timeout_seconds': self.spec.timeout_seconds,
                'notes': self.spec.notes,
            }
        return payload
