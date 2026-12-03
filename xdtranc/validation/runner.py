"""Pairing runner.

Runs the original C++ sample and the generated Cangjie project with the same
input, then compares observable behaviour.  A case is ``passed`` only when both
programs were actually executed and their stdout plus exit code matched.

The command runner is injectable so unit tests can exercise every state without
a C++ compiler or the Cangjie SDK.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .models import CaseResult, CaseSpec

ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
# cjpm appends a runner trailer after the program's own stdout.
TRAILER_RE = re.compile(r'\n?cjpm run finished\s*$')


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub('', text or '')


def normalize(text: str) -> str:
    """Strip ANSI + cjpm trailer, unify newlines, drop the trailing newline."""
    text = strip_ansi(text).replace('\r\n', '\n').replace('\r', '\n')
    text = TRAILER_RE.sub('', text)
    return text.rstrip('\n')


def _snip(text: str, limit: int = 8000) -> str:
    text = text or ''
    if len(text) <= limit:
        return text
    return text[:limit] + f'\n...[truncated {len(text) - limit} chars]'


@dataclass
class CommandOutcome:
    returncode: int = 0
    stdout: str = ''
    stderr: str = ''
    seconds: float = 0.0
    timed_out: bool = False
    error: str = ''

    def as_dict(self) -> dict:
        return {
            'exit': self.returncode,
            'stdout': _snip(self.stdout),
            'stderr': _snip(self.stderr),
            'seconds': self.seconds,
            'timed_out': self.timed_out,
            'error': self.error,
        }


class CommandRunner(Protocol):
    def run(self, argv: list[str], cwd: Path, timeout: int, stdin: str = '') -> CommandOutcome:
        ...


def cangjie_root() -> Path | None:
    """Locate the installed Cangjie SDK without relying on the ambient PATH."""
    env = os.environ.get('CANGJIE_HOME')
    if env and Path(env).is_dir():
        return Path(env)
    candidates = [
        Path(r'D:\Cangjie\1.0.6\cangjie'),
        Path(r'C:\Cangjie\1.0.6\cangjie'),
        Path.home() / 'Cangjie' / '1.0.6' / 'cangjie',
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    for base in (Path(r'D:\Cangjie'), Path(r'C:\Cangjie')):
        if not base.is_dir():
            continue
        for candidate in sorted(base.glob('*/cangjie'), reverse=True):
            if candidate.is_dir():
                return candidate
    return None


def _path_value(env: dict[str, str]) -> str:
    """Windows keeps the variable named ``Path``; read it case-insensitively."""
    for key, value in env.items():
        if key.lower() == 'path':
            return value
    return ''


def build_env() -> dict[str, str]:
    """Ambient environment plus the SDK bin/runtime directories."""
    env = dict(os.environ)
    root = cangjie_root()
    if root is None:
        return env
    env['CANGJIE_HOME'] = str(root)
    parts = [
        root / 'bin',
        root / 'tools' / 'bin',
        root / 'runtime' / 'lib' / 'windows_x86_64_cjnative',
        root / 'lib' / 'windows_x86_64_cjnative',
    ]
    prefix = [str(part) for part in parts if part.is_dir()]
    if prefix:
        path_key = next((key for key in env if key.lower() == 'path'), 'PATH')
        env[path_key] = os.pathsep.join(prefix + [env.get(path_key, '')])
    return env


def cangjie_available() -> bool:
    return shutil.which('cjpm', path=_path_value(build_env())) is not None


def cjpm_executable() -> str:
    """Absolute cjpm path; Windows CreateProcess ignores the child env PATH."""
    return shutil.which('cjpm', path=_path_value(build_env())) or 'cjpm'


def find_cxx(explicit: str | None = None) -> Path | None:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_cxx = os.environ.get('CXX')
    if env_cxx:
        candidates.append(env_cxx)
    env_path = _path_value(build_env())
    for name in ('clang++.exe', 'clang++', 'g++.exe', 'g++', 'cl.exe'):
        found = shutil.which(name, path=env_path)
        if found:
            candidates.append(found)
    candidates.extend([
        r'C:\Program Files\LLVM\bin\clang++.exe',
        r'C:\Program Files\LLVM\bin\clang.exe',
    ])
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            return path.resolve()
    return None


class SubprocessRunner:
    """Real command runner used outside unit tests."""

    def __init__(self, env: dict[str, str] | None = None) -> None:
        self._env = env if env is not None else build_env()

    def run(self, argv: list[str], cwd: Path, timeout: int, stdin: str = '') -> CommandOutcome:
        started = time.monotonic()
        try:
            proc = subprocess.run(
                argv,
                cwd=str(cwd),
                input=stdin.encode('utf-8') if stdin else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                env=self._env,
                shell=False,
            )
            return CommandOutcome(
                returncode=proc.returncode,
                stdout=proc.stdout.decode('utf-8', errors='replace'),
                stderr=proc.stderr.decode('utf-8', errors='replace'),
                seconds=round(time.monotonic() - started, 3),
            )
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout.decode('utf-8', errors='replace') if isinstance(exc.stdout, bytes) else (exc.stdout or '')
            err = exc.stderr.decode('utf-8', errors='replace') if isinstance(exc.stderr, bytes) else (exc.stderr or '')
            return CommandOutcome(
                returncode=-1,
                stdout=out,
                stderr=err,
                seconds=round(time.monotonic() - started, 3),
                timed_out=True,
                error=f'timeout after {timeout}s',
            )
        except OSError as exc:
            return CommandOutcome(
                returncode=-1,
                seconds=round(time.monotonic() - started, 3),
                error=f'{type(exc).__name__}: {exc}',
            )


def ascii_root() -> Path:
    """Pick a writable ASCII-only temp root (cjpm 1.0.6 rejects non-ASCII paths)."""
    candidates = [tempfile.gettempdir(), os.environ.get('PUBLIC'), r'C:\Users\Public']
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        try:
            if path.is_dir() and str(path.resolve()).isascii():
                return path
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def needs_ascii_workaround(path: str | Path) -> bool:
    if os.name != 'nt':
        return False
    try:
        return not str(Path(path).resolve()).isascii()
    except OSError:
        return False


def prepare_build_dir(target: Path, destination: Path) -> Path:
    """Return a buildable copy of *target*; copy only when the path is non-ASCII."""
    if not needs_ascii_workaround(target):
        return target
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        target,
        destination,
        ignore=shutil.ignore_patterns('target', '.cjpm', '__pycache__'),
    )
    return destination


def _rewrite_paths(record: dict, build_dir: Path, target: Path) -> None:
    """Point diagnostics at the user-visible target instead of the temp copy."""
    if Path(build_dir) == Path(target):
        return
    for key in ('stdout', 'stderr'):
        text = record.get(key)
        if isinstance(text, str) and text:
            record[key] = text.replace(str(build_dir), str(target))


def _blocked(spec: CaseSpec, reason: str, *, cpp=None, cangjie=None, compared=None) -> CaseResult:
    return CaseResult(
        case_id=spec.id,
        status='blocked',
        reason=reason,
        cpp=cpp or {},
        cangjie=cangjie or {},
        compared=compared or {},
    )


def _failed(spec: CaseSpec, reason: str, *, cpp=None, cangjie=None, compared=None) -> CaseResult:
    """A determinable conversion failure (not a missing tool or timeout)."""
    return CaseResult(
        case_id=spec.id,
        status='failed',
        reason=reason,
        cpp=cpp or {},
        cangjie=cangjie or {},
        compared=compared or {},
    )


def evaluate(
    spec: CaseSpec,
    target: Path | None,
    *,
    runner: CommandRunner | None = None,
    cxx: Path | None = None,
    work_root: Path | None = None,
    timeout: int | None = None,
    missing_reason: str = '',
) -> CaseResult:
    """Run one case through the C++ baseline and the generated Cangjie target."""
    if target is None:
        return CaseResult(case_id=spec.id, status='missing', reason=missing_reason or 'no_generated_target')
    if spec.blocked_reason:
        return _blocked(spec, f'declared_blocked:{spec.blocked_reason}')

    limit = timeout or spec.timeout_seconds or 120
    runner = runner or SubprocessRunner()
    work = Path(work_root) if work_root is not None else Path(ascii_root()) / 'xdtranc-validation'
    work.mkdir(parents=True, exist_ok=True)

    cxx_path = cxx if cxx is not None else find_cxx()
    if cxx_path is None:
        return _blocked(spec, 'tool_missing:clang++')

    # --- C++ baseline ---------------------------------------------------
    cpp_exe = work / 'cpp' / f'{spec.id}.exe'
    cpp_exe.parent.mkdir(parents=True, exist_ok=True)
    compile_cmd = [str(cxx_path), '-std=c++17', '-O2']
    # Windows MinGW: Cangjie's tools/bin also ships libwinpthread-1.dll.  The
    # validation env prepends Cangjie for cjpm, which can make the C++ baseline
    # load the wrong DLL at runtime (0xC0000139).  Static libstdc++/libgcc
    # avoids that cross-toolchain dependency; non-MinGW compilers are untouched.
    if os.name == 'nt' and cxx_path.name.lower().startswith(('g++', 'gcc')):
        compile_cmd.append('-static')
    for include in spec.include_dirs:
        compile_cmd.append(f'-I{(spec.case_dir / include).resolve()}')
    compile_cmd.extend(str(spec.case_dir / source) for source in spec.sources)
    compile_cmd.extend(['-o', str(cpp_exe)])
    compiled = runner.run(compile_cmd, spec.case_dir, limit, spec.stdin)
    cpp_record = {'compiled': False, 'compile': compiled.as_dict()}
    if compiled.timed_out:
        return _blocked(spec, 'cpp_compile_timeout', cpp=cpp_record)
    if compiled.error or compiled.returncode != 0:
        return _blocked(spec, 'cpp_compile_failed', cpp=cpp_record)
    cpp_record['compiled'] = True

    ran = runner.run([str(cpp_exe), *spec.argv], spec.case_dir, limit, spec.stdin)
    cpp_record.update(ran.as_dict())
    if ran.timed_out:
        return _blocked(spec, 'cpp_run_timeout', cpp=cpp_record)
    if ran.error or ran.returncode != 0:
        return _blocked(spec, 'cpp_baseline_invalid', cpp=cpp_record)

    expected = normalize(spec.expected)
    actual_cpp = normalize(ran.stdout)
    cpp_record['stdout_normalized'] = actual_cpp
    if actual_cpp != expected:
        return _blocked(
            spec,
            'cpp_baseline_mismatch',
            cpp=cpp_record,
            compared={'expected_stdout': expected, 'actual_cpp_stdout': actual_cpp},
        )

    # --- generated Cangjie target --------------------------------------
    if not cangjie_available():
        return _blocked(spec, 'tool_missing:cjpm', cpp=cpp_record)

    build_dir = prepare_build_dir(target, work / 'cj' / spec.id)
    cjpm = cjpm_executable()
    built = runner.run([cjpm, 'build'], build_dir, limit)
    cangjie_record = {'built': False, 'build': built.as_dict()}
    _rewrite_paths(cangjie_record['build'], build_dir, target)
    if built.timed_out:
        return _blocked(spec, 'build_timeout', cpp=cpp_record, cangjie=cangjie_record)
    if built.error:
        return _blocked(spec, 'tool_error:cjpm_build', cpp=cpp_record, cangjie=cangjie_record)
    if built.returncode != 0:
        return _failed(spec, 'build_failed', cpp=cpp_record, cangjie=cangjie_record)
    cangjie_record['built'] = True

    run_cmd = [cjpm, 'run']
    if spec.argv:
        run_cmd.extend(['--', *spec.argv])
    cj_ran = runner.run(run_cmd, build_dir, limit, spec.stdin)
    cangjie_record.update(cj_ran.as_dict())
    _rewrite_paths(cangjie_record, build_dir, target)
    if cj_ran.timed_out:
        return _blocked(spec, 'run_timeout', cpp=cpp_record, cangjie=cangjie_record)
    if cj_ran.error:
        return _failed(spec, 'run_error', cpp=cpp_record, cangjie=cangjie_record)

    actual_cj = normalize(cj_ran.stdout)
    cangjie_record['stdout_normalized'] = actual_cj
    compared = {
        'expected_stdout': expected,
        'actual_cpp_stdout': actual_cpp,
        'actual_cangjie_stdout': actual_cj,
        'expected_exit': 0,
        'actual_cpp_exit': ran.returncode,
        'actual_cangjie_exit': cj_ran.returncode,
        'stdout_match': actual_cj == expected,
        'exit_match': cj_ran.returncode == 0,
    }
    if compared['stdout_match'] and compared['exit_match']:
        return CaseResult(spec.id, 'passed', '', cpp_record, cangjie_record, compared)
    if not compared['stdout_match'] and not compared['exit_match']:
        reason = 'output_and_exit_mismatch'
    elif not compared['stdout_match']:
        reason = 'output_mismatch'
    else:
        reason = 'nonzero_exit'
    return CaseResult(spec.id, 'failed', reason, cpp_record, cangjie_record, compared)
