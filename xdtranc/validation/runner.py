"""Paired C++ / Cangjie runner.

The runner is intentionally free of model calls: it only consumes artefacts
that already exist under ``_work/cases/<case>/target``.  Command execution is
injectable so unit tests can exercise every branch without a C++ compiler or
a Cangjie SDK.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .models import (
    BLOCKED,
    FAILED,
    MISSING,
    PASSED,
    REASON_BLOCKED_BY_SPEC,
    REASON_CANGJIE_BUILD_FAILED,
    REASON_CANGJIE_EXEC_ERROR,
    REASON_CANGJIE_RUN_FAILED,
    REASON_CANGJIE_TIMEOUT,
    REASON_CPP_BASELINE_EXIT,
    REASON_CPP_BASELINE_MISMATCH,
    REASON_CPP_COMPILE_FAILED,
    REASON_CPP_COMPILE_TIMEOUT,
    REASON_CPP_EXEC_ERROR,
    REASON_CPP_TIMEOUT,
    REASON_EXIT_MISMATCH,
    REASON_LABELS,
    REASON_OUTPUT_AND_EXIT_MISMATCH,
    REASON_OUTPUT_MISMATCH,
    REASON_TOOL_MISSING,
    CaseResult,
    CaseSpec,
    CommandResult,
)
from .registry import CasePlan

ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
CJPM_TRAILER = 'cjpm run finished'
BUILD_ERROR_RE = re.compile(
    r'(?im)(^|\n)\s*(?:error|Error)\s*:|cjpm build failed|failed to obtain package import information'
)

Executor = Callable[..., CommandResult]


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub('', text or '')


def normalize_text(text: str) -> str:
    """Normalise newlines and drop trailing blank lines for comparison."""
    return (text or '').replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')


def clean_cangjie_stdout(text: str) -> str:
    """Remove ANSI escapes and the ``cjpm run finished`` trailer.

    Only the documented trailer is removed.  Program output itself is kept
    verbatim apart from newline normalisation.
    """
    normalised = strip_ansi(text or '')
    normalised = normalised.replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')
    lines = normalised.split('\n')
    while lines and lines[-1].strip() == CJPM_TRAILER:
        lines.pop()
    return '\n'.join(lines).rstrip('\n')


def _decode(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, bytes):
        return value.decode('utf-8', errors='replace')
    return str(value)


class SubprocessExecutor:
    """Default executor used outside unit tests."""

    def __init__(self, base_env: Optional[Dict[str, str]] = None):
        self.base_env = dict(base_env) if base_env else None

    def __call__(self, argv: Sequence[str], cwd: Any, stdin_text: str = '',
                 timeout: float = 120.0,
                 env: Optional[Dict[str, str]] = None) -> CommandResult:
        started = time.time()
        actual_env = dict(env if env is not None else (self.base_env or os.environ))
        command = [str(part) for part in argv]
        try:
            proc = subprocess.run(
                command,
                cwd=str(cwd),
                input=(stdin_text or '').encode('utf-8'),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                env=actual_env,
            )
            return CommandResult(
                argv=command,
                cwd=str(cwd),
                exit_code=proc.returncode,
                stdout=_decode(proc.stdout),
                stderr=_decode(proc.stderr),
                duration_seconds=round(time.time() - started, 3),
            )
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                argv=command,
                cwd=str(cwd),
                stdout=_decode(exc.stdout),
                stderr=_decode(exc.stderr),
                timed_out=True,
                error='timeout after %ss' % timeout,
                duration_seconds=round(time.time() - started, 3),
            )
        except OSError as exc:
            return CommandResult(
                argv=command,
                cwd=str(cwd),
                error='%s: %s' % (type(exc).__name__, exc),
                duration_seconds=round(time.time() - started, 3),
            )


def _which(name: str, env: Optional[Dict[str, str]] = None) -> Optional[str]:
    path = (env or os.environ).get('PATH')
    found = shutil.which(name, path=path)
    return str(Path(found).resolve()) if found else None


def find_cxx(explicit: Optional[str] = None,
             env: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Locate clang++ only; the acceptance contract names clang++ explicitly."""
    if explicit:
        return explicit
    candidates = [
        _which('clang++', env),
        _which('clang++.exe', env),
        r'C:\Program Files\LLVM\bin\clang++.exe',
        r'C:\Program Files\LLVM\bin\clang.exe',
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    return None


def default_cangjie_home(env: Optional[Dict[str, str]] = None) -> Optional[Path]:
    env = env or os.environ
    for raw in (env.get('CANGJIE_HOME'), r'D:\Cangjie\1.0.6\cangjie'):
        if raw and Path(raw).is_dir():
            return Path(raw).resolve()
    return None


def find_cjpm(explicit: Optional[str] = None,
              env: Optional[Dict[str, str]] = None,
              cangjie_home: Optional[Path] = None) -> Optional[str]:
    if explicit:
        return explicit
    env = env or os.environ
    candidates: List[str] = []
    for name in ('cjpm', 'cjpm.exe'):
        found = _which(name, env)
        if found:
            candidates.append(found)
    home = cangjie_home or default_cangjie_home(env)
    if home:
        for rel in ('bin', 'tools/bin'):
            for name in ('cjpm.exe', 'cjpm'):
                candidates.append(str((Path(home) / rel / name)))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    return None


def cangjie_environment(base_env: Optional[Dict[str, str]] = None,
                        cangjie_home: Optional[Any] = None) -> Dict[str, str]:
    """Return an env with SDK ``bin``/runtime directories prepended to PATH."""
    env = dict(base_env if base_env is not None else os.environ)
    home = Path(cangjie_home) if cangjie_home else default_cangjie_home(env)
    if home is None or not Path(home).is_dir():
        return env
    root = Path(home)
    env['CANGJIE_HOME'] = str(root)
    directories: List[str] = []
    for rel in (
        'bin',
        'tools/bin',
        'runtime/lib/windows_x86_64_cjnative',
        'lib/windows_x86_64_cjnative',
    ):
        candidate = root / rel
        if candidate.is_dir():
            directories.append(str(candidate))
    for pattern in ('runtime/lib/*', 'lib/*'):
        for candidate in sorted(root.glob(pattern)):
            if not candidate.is_dir():
                continue
            lowered = candidate.name.lower()
            if any(token in lowered for token in ('windows', 'linux', 'darwin', 'mac')):
                if str(candidate) not in directories:
                    directories.append(str(candidate))
    if directories:
        env['PATH'] = os.pathsep.join(directories + [env.get('PATH', '')])
    return env


def _summary_text(spec: CaseSpec, code: str, detail: str = '') -> str:
    label = REASON_LABELS.get(code, code)
    return '%s: %s' % (label, detail) if detail else label


class Validator:
    """Run paired cases and classify them into the frozen four states."""

    def __init__(self, executor: Optional[Executor] = None,
                 cxx: Optional[Any] = None,
                 cjpm: Optional[Any] = None,
                 timeout_seconds: float = 120.0,
                 cangjie_home: Optional[Any] = None,
                 env: Optional[Dict[str, str]] = None):
        self.env = dict(env) if env is not None else None
        self.executor: Executor = executor or SubprocessExecutor(self.env)
        self.cxx = str(cxx) if cxx else find_cxx(None, self.env)
        self.cangjie_home = Path(cangjie_home) if cangjie_home else default_cangjie_home(self.env)
        self.cjpm = str(cjpm) if cjpm else find_cjpm(None, self.env, self.cangjie_home)
        self.timeout_seconds = float(timeout_seconds or 120.0)
        self.cangjie_env = cangjie_environment(self.env, self.cangjie_home)

    def toolchain(self) -> Dict[str, Any]:
        return {
            'cxx': self.cxx,
            'cjpm': self.cjpm,
            'cangjie_home': str(self.cangjie_home) if self.cangjie_home else None,
            'python': '%s.%s.%s' % (
                sys.version_info.major,
                sys.version_info.minor,
                sys.version_info.micro,
            ),
        }

    def validate_all(self, plans: Sequence[CasePlan]) -> List[CaseResult]:
        return [self.validate(plan) for plan in plans]

    def validate(self, plan: CasePlan) -> CaseResult:
        spec = plan.spec
        if plan.missing_reason:
            return CaseResult(
                case_id=spec.case_id,
                status=MISSING,
                reason_code=plan.missing_reason,
                reason=_summary_text(spec, plan.missing_reason,
                                     str(plan.target) if plan.target else ''),
                spec=spec,
            )
        if spec.blocked_reason:
            return CaseResult(
                case_id=spec.case_id,
                status=BLOCKED,
                reason_code=REASON_BLOCKED_BY_SPEC,
                reason=spec.blocked_reason,
                spec=spec,
            )
        if not self.cxx:
            return self._blocked(
                spec, REASON_TOOL_MISSING,
                'clang++ 不在 PATH 中，无法建立 C++ 基线')
        if not self.cjpm:
            return self._blocked(
                spec, REASON_TOOL_MISSING,
                'cjpm 不在 PATH 中，无法运行仓颉程序')

        cpp, cpp_reason, cpp_detail = self._run_cpp(spec)
        if cpp_reason:
            return self._blocked(spec, cpp_reason, cpp_detail, cpp=cpp)

        cangjie, cj_reason, cj_detail = self._run_cangjie(spec, plan.target)
        if cj_reason:
            return self._blocked(spec, cj_reason, cj_detail, cpp=cpp, cangjie=cangjie)

        cpp_stdout = normalize_text(cpp.stdout)
        cj_stdout = normalize_text(clean_cangjie_stdout(cangjie.stdout))
        stdout_match = cpp_stdout == cj_stdout
        exit_match = cpp.exit_code == cangjie.exit_code
        compared = {
            'expected_source': 'cpp_runtime',
            'stdout_match': stdout_match,
            'exit_match': exit_match,
            'cpp_exit_code': cpp.exit_code,
            'cangjie_exit_code': cangjie.exit_code,
            'cpp_stdout': cpp_stdout[:4000],
            'cangjie_stdout': cj_stdout[:4000],
        }
        if stdout_match and exit_match:
            return CaseResult(
                case_id=spec.case_id,
                status=PASSED,
                reason_code='',
                reason='',
                cpp=cpp,
                cangjie=cangjie,
                compared=compared,
                spec=spec,
            )
        if not stdout_match and not exit_match:
            code = REASON_OUTPUT_AND_EXIT_MISMATCH
        elif not stdout_match:
            code = REASON_OUTPUT_MISMATCH
        else:
            code = REASON_EXIT_MISMATCH
        detail = 'cpp exit=%s stdout=%r; cangjie exit=%s stdout=%r' % (
            cpp.exit_code, cpp_stdout[:400], cangjie.exit_code, cj_stdout[:400])
        return CaseResult(
            case_id=spec.case_id,
            status=FAILED,
            reason_code=code,
            reason=_summary_text(spec, code, detail),
            cpp=cpp,
            cangjie=cangjie,
            compared=compared,
            spec=spec,
        )

    def _blocked(self, spec: CaseSpec, code: str, detail: str,
                 cpp: Optional[CommandResult] = None,
                 cangjie: Optional[CommandResult] = None,
                 compared: Optional[Dict[str, Any]] = None) -> CaseResult:
        return CaseResult(
            case_id=spec.case_id,
            status=BLOCKED,
            reason_code=code,
            reason=_summary_text(spec, code, detail),
            cpp=cpp,
            cangjie=cangjie,
            compared=dict(compared or {'expected_source': 'cpp_runtime'}),
            spec=spec,
        )

    def _run_cpp(self, spec: CaseSpec) -> Any:
        """Return (CommandResult | None, reason_code, detail)."""
        case_dir = Path(spec.case_dir).resolve() if spec.case_dir else None
        if case_dir is None:
            return None, REASON_CPP_COMPILE_FAILED, 'case directory is missing'
        workdir = tempfile.mkdtemp(prefix='xdtranc-validation-')
        try:
            exe = str(Path(workdir) / 'case.exe')
            argv = [str(self.cxx), '-std=c++17', '-O2']
            for include in spec.include_dirs:
                argv.append('-I%s' % (case_dir / include).resolve())
            for source in spec.sources:
                argv.append(str((case_dir / source).resolve()))
            argv.extend(['-o', exe])
            compiled = self.executor(argv, str(case_dir), '', self.timeout_seconds)
            if compiled.timed_out:
                return compiled, REASON_CPP_COMPILE_TIMEOUT, 'C++ baseline compile timed out'
            if compiled.error:
                return compiled, REASON_CPP_EXEC_ERROR, compiled.error
            if compiled.exit_code != 0:
                return compiled, REASON_CPP_COMPILE_FAILED, (compiled.stderr or 'compile failed')[-1000:]
            run = self.executor([exe] + list(spec.argv), workdir, spec.stdin, self.timeout_seconds)
            if run.timed_out:
                return run, REASON_CPP_TIMEOUT, 'C++ baseline run timed out'
            if run.error:
                return run, REASON_CPP_EXEC_ERROR, run.error
            expected = normalize_text(spec.expected)
            actual = normalize_text(run.stdout)
            if expected != actual:
                return run, REASON_CPP_BASELINE_MISMATCH, (
                    'case.json expected=%r, C++ actual=%r' % (expected[:400], actual[:400]))
            if run.exit_code != 0:
                return run, REASON_CPP_BASELINE_EXIT, (
                    'C++ baseline exited with %s' % run.exit_code)
            return run, '', ''
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _run_cangjie(self, spec: CaseSpec, target: Optional[Path]) -> Any:
        if target is None:
            return None, REASON_CANGJIE_EXEC_ERROR, 'target directory is missing'
        argv = [str(self.cjpm), 'run']
        if spec.argv:
            argv.extend(['--'] + list(spec.argv))
        result = self.executor(
            argv,
            str(Path(target).resolve()),
            spec.stdin,
            spec.timeout_seconds,
            env=self.cangjie_env,
        )
        if result.timed_out:
            return result, REASON_CANGJIE_TIMEOUT, 'cjpm run timed out after %ss' % spec.timeout_seconds
        if result.error:
            return result, REASON_CANGJIE_EXEC_ERROR, result.error
        cleaned = clean_cangjie_stdout(result.stdout)
        if result.exit_code != 0 and not cleaned.strip():
            if BUILD_ERROR_RE.search(result.stderr or ''):
                return result, REASON_CANGJIE_BUILD_FAILED, (result.stderr or '')[-1000:]
            return result, REASON_CANGJIE_RUN_FAILED, (
                'cjpm run exited with %s and produced no stdout' % result.exit_code)
        return result, '', ''
