"""Run the XDtranC benchmark corpus.

Default mode is ``analyze``: it validates that every C++ sample compiles and
produces its expected output, then runs the engine's analyze stage on each
case.  ``convert`` is opt-in because it calls the model provider and can be
slow/expensive.

Artifacts are written under ``outputs/benchmark/<run-id>/``:
    results.json
    results.csv
    summary.md
    cases/<id>/plan.json, report.json
    cpp/<id>.exe
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / 'benchmark' / 'cases'
ENGINE = ROOT / 'xdtranc' / 'engine.py'


def find_cxx(explicit: str | None = None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get('CXX')
    if env:
        candidates.append(env)
    for name in ('clang++.exe', 'clang++', 'g++.exe', 'g++', 'cl.exe'):
        found = shutil.which(name)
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


ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')


def normalize(text: str) -> str:
    return text.replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub('', text or '')


def run_command(command: list[str], cwd: Path, timeout: int) -> tuple[int, str, str, float]:
    started = time.time()
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        return (
            proc.returncode,
            proc.stdout.decode('utf-8', errors='replace'),
            proc.stderr.decode('utf-8', errors='replace'),
            round(time.time() - started, 3),
        )
    except subprocess.TimeoutExpired:
        return -1, '', f'timeout after {timeout}s', round(time.time() - started, 3)
    except OSError as exc:
        return -1, '', f'{type(exc).__name__}: {exc}', round(time.time() - started, 3)


def ensure_cangjie_on_path() -> None:
    """Make the installed Cangjie SDK visible to cjpm subprocesses.

    The GUI/engine may be launched from a shell whose environment was created
    before the SDK was installed.  If ``cjpm`` is not on PATH, prepend the
    standard SDK layout used by this workspace.
    """
    if shutil.which('cjpm') and shutil.which('cjc'):
        return
    root = Path(os.environ.get('CANGJIE_HOME') or r'D:\Cangjie\1.0.6\cangjie')
    if not root.is_dir():
        return
    candidates = [
        root / 'bin',
        root / 'tools' / 'bin',
        root / 'runtime' / 'lib' / 'windows_x86_64_cjnative',
        root / 'lib' / 'windows_x86_64_cjnative',
    ]
    prefix = [str(path) for path in candidates if path.is_dir()]
    if not prefix:
        return
    os.environ['CANGJIE_HOME'] = str(root)
    os.environ['PATH'] = ';'.join(prefix + [os.environ.get('PATH', '')])


def discover(cases_dir: Path, selected: list[str] | None = None) -> list[dict]:
    cases = []
    for directory in sorted(path for path in cases_dir.iterdir() if path.is_dir()):
        metadata = directory / 'case.json'
        if not metadata.is_file():
            continue
        data = json.loads(metadata.read_text(encoding='utf-8-sig'))
        if selected and data['id'] not in selected:
            continue
        data['_dir'] = directory
        cases.append(data)
    return cases


def parse_test_total(text: str) -> int | None:
    """Extract the case count from a ``cjpm test`` summary.

    ``cjpm test`` exits 0 even when the generated project has no tests
    (``TOTAL: 0``).  A zero exit code alone must never become ``passed``.
    """
    match = re.search(r'TOTAL:\s*(\d+)', strip_ansi(text or ''))
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def verification_status(tests: dict) -> str | None:
    """Return the honest tests status for the default benchmark report."""
    status = tests.get('status')
    if status != 'passed':
        return status
    total = parse_test_total(tests.get('stdout', ''))
    if not total:
        return 'unverified'
    return status


def run_paired_validation(out_root: Path, work_dir: Path, cxx: str | None,
                          timeout: int) -> dict:
    """Run xdtranc.validation against the just-produced convert artefacts."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from xdtranc.validation.report import run_validation

    outcome = run_validation(
        cases_dir=CASES_DIR,
        run_dir=work_dir,
        out_dir=out_root / 'validation',
        cxx=cxx,
        timeout_seconds=timeout,
    )
    return outcome['summary']


def check_cpp(case: dict, cxx: Path, out_dir: Path, timeout: int) -> dict:
    directory = case['_dir']
    exe = out_dir / f"{case['id']}.exe"
    command = [str(cxx), '-std=c++17', '-O2']
    for include in case.get('include_dirs', []):
        command.append(f'-I{(directory / include).resolve()}')
    command.extend(str(directory / source) for source in case['sources'])
    command.extend(['-o', str(exe)])
    code, _, stderr, _ = run_command(command, directory, timeout)
    if code != 0:
        return {'status': 'fail', 'detail': (stderr or 'compile failed')[:2000]}
    code, stdout, stderr, _ = run_command(
        [str(exe), *case.get('argv', [])], directory, timeout)
    if code != 0:
        return {'status': 'fail', 'detail': f'run exit {code}: {(stderr or stdout)[:1000]}'}
    expected = normalize(case.get('expected', ''))
    actual = normalize(stdout)
    if actual != expected:
        return {
            'status': 'fail',
            'detail': f'expected={expected!r} actual={actual!r}',
        }
    return {'status': 'pass', 'detail': ''}


def engine_stage(case: dict, out_dir: Path, mode: str, config: str | None,
                 timeout: int) -> dict:
    command = [sys.executable, str(ENGINE), str(case['_dir']), str(out_dir), '--mode', mode]
    if config:
        command.extend(['--config', config])
    code, stdout, stderr, seconds = run_command(command, ROOT, timeout)
    report = {}
    plan = {}
    report_path = out_dir / 'report.json'
    plan_path = out_dir / 'plan.json'
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding='utf-8-sig'))
        except json.JSONDecodeError:
            report = {}
    if plan_path.is_file():
        try:
            plan = json.loads(plan_path.read_text(encoding='utf-8-sig'))
        except json.JSONDecodeError:
            plan = {}
    status = report.get('status', 'failed')
    tests = report.get('tests') or {}
    test_stdout = strip_ansi(tests.get('stdout', ''))
    # cjpm appends a runner trailer after the program's own stdout.
    test_stdout = re.sub(r'\n?cjpm run finished\s*$', '', test_stdout)
    test_stderr = strip_ansi(tests.get('stderr', ''))
    expected = normalize(case.get('expected', ''))
    actual = normalize(test_stdout)
    raw_tests_status = tests.get('status')
    output_match = raw_tests_status == 'passed' and actual == expected
    if mode != 'convert':
        s1 = 'skip'
        test_detail = ''
    elif output_match:
        s1 = 'pass'
        test_detail = ''
    else:
        s1 = 'fail'
        test_detail = (f'expected={expected!r} actual={actual!r} '
                       f'tests={tests.get("status")!r} stderr={test_stderr[-800:]!r}')
    return {
        'returncode': code,
        'seconds': seconds,
        'status': status,
        'ok': code == 0 and status not in ('blocked', 'failed'),
        'chunks': len(plan.get('chunks', [])),
        'source_lines': plan.get('source_lines', 0),
        'warnings': len(plan.get('warnings', [])),
        'analysis': plan.get('analysis'),
        'compile': (report.get('compile') or {}).get('status'),
        'tests': verification_status(tests),
        's1': s1,
        'test_detail': test_detail,
        'repairs': len(report.get('repairs', [])),
        'error': (stderr or stdout)[-1500:] if code != 0 else '',
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='XDtranC benchmark runner')
    parser.add_argument('--mode', choices=('analyze', 'convert'), default='analyze')
    parser.add_argument('--config', default=None, help='engine config for convert mode')
    parser.add_argument('--out', default=None, help='artifact directory')
    parser.add_argument('--cxx', default=None, help='C++ compiler for corpus self-check')
    parser.add_argument('--no-check-cpp', action='store_true')
    parser.add_argument('--case', action='append', default=None, help='only these case ids')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--validation', action='store_true',
                        help='run paired C++/Cangjie validation after convert')
    args = parser.parse_args(argv)

    if args.mode == 'convert' and not args.config:
        parser.error('--mode convert requires --config')
    if args.validation and args.mode != 'convert':
        print('--validation only applies to --mode convert', file=sys.stderr)

    ensure_cangjie_on_path()
    cxx = find_cxx(args.cxx)
    cases = discover(CASES_DIR, args.case)
    if not cases:
        print('no benchmark cases found', file=sys.stderr)
        return 2

    run_id = datetime.now().strftime('%Y%m%d-%H%M%S')
    out_root = Path(args.out) if args.out else ROOT / 'outputs' / 'benchmark' / run_id
    if not out_root.is_absolute():
        out_root = ROOT / out_root
    out_root.mkdir(parents=True, exist_ok=True)
    work_dir = out_root / '_work'
    cpp_dir = work_dir / 'cpp'
    cpp_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for index, case in enumerate(cases, 1):
        print(f"[{index}/{len(cases)}] {case['id']} {case['title']}")
        row = {
            'id': case['id'],
            'title': case['title'],
            'level': case['level'],
            'features': ','.join(case.get('features', [])),
            'cpp_check': 'skip',
            'cpp_detail': '',
            'analyze': 'fail',
            'chunks': 0,
            'source_lines': 0,
            'warnings': 0,
            'analysis': '',
            'seconds': 0,
            'compile': '',
            'tests': '',
            's1': 'skip',
            'test_detail': '',
            'repairs': 0,
            'error': '',
        }
        if not args.no_check_cpp:
            if cxx is None:
                row['cpp_detail'] = 'no C++ compiler found'
            else:
                checked = check_cpp(case, cxx, cpp_dir, args.timeout)
                row['cpp_check'] = checked['status']
                row['cpp_detail'] = checked['detail']
        result = engine_stage(case, work_dir / 'cases' / case['id'],
                              args.mode, args.config, args.timeout)
        row.update({
            'analyze': 'ok' if result['ok'] else 'fail',
            'chunks': result['chunks'],
            'source_lines': result['source_lines'],
            'warnings': result['warnings'],
            'analysis': result['analysis'] or '',
            'seconds': result['seconds'],
            'compile': result['compile'] or '',
            'tests': result['tests'] or '',
            's1': result['s1'],
            'test_detail': result['test_detail'],
            'repairs': result['repairs'],
            'error': result['error'],
        })
        rows.append(row)

    results_path = out_root / 'results.json'
    results_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')

    validation_summary = None
    if args.validation and args.mode == 'convert':
        print('running paired validation ...')
        try:
            validation_summary = run_paired_validation(
                out_root, work_dir, args.cxx, args.timeout)
        except Exception as exc:
            # A validation failure must not discard the convert results that
            # were already written above.
            print('paired validation failed: %s' % exc, file=sys.stderr)
            validation_summary = {
                'error': str(exc),
                'total': 0,
                'statuses': {},
                'failure_rate_denominator': 0,
                'test_failure_rate': None,
            }

    fields = ['id', 'title', 'level', 'features', 'cpp_check', 'cpp_detail',
              'analyze', 'chunks', 'source_lines', 'warnings', 'analysis',
              'seconds', 'compile', 'tests', 's1', 'test_detail', 'repairs', 'error']
    with (out_root / 'results.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    cpp_pass = sum(1 for row in rows if row['cpp_check'] == 'pass')
    analyze_pass = sum(1 for row in rows if row['analyze'] == 'ok')
    compile_pass = sum(1 for row in rows if row['compile'] == 'passed')
    s1_pass = sum(1 for row in rows if row['s1'] == 'pass')
    is_convert = args.mode == 'convert'
    if is_convert:
        failures = [row for row in rows
                    if row['cpp_check'] == 'fail'
                    or row['compile'] != 'passed'
                    or row['s1'] != 'pass']
    else:
        failures = [row for row in rows
                    if row['cpp_check'] == 'fail' or row['analyze'] != 'ok']
    lines = [
        '# XDtranC benchmark baseline',
        '',
        f'- Generated: {datetime.now().isoformat(timespec="seconds")}',
        f'- Mode: `{args.mode}`',
        f'- Cases: {total}',
        f'- C++ self-check: {cpp_pass}/{total}',
    ]
    if is_convert:
        lines.extend([
            f'- Compile (S0): {compile_pass}/{total}',
            f'- S1 stdout match: {s1_pass}/{total}',
        ])
    else:
        lines.append(f'- Analyze stage: {analyze_pass}/{total}')
    lines.extend([
        f'- C++ compiler: `{cxx}`' if cxx else '- C++ compiler: not found',
        f'- Command: `python benchmark/run.py --mode {args.mode}`',
        '',
        '## Cases',
        '',
    ])
    if is_convert:
        lines.extend([
            '| id | title | level | C++ | compile | tests | S1 | chunks | seconds |',
            '| --- | --- | --- | --- | --- | --- | --- | --- | --- |',
        ])
        for row in rows:
            lines.append(
                f"| {row['id']} | {row['title']} | {row['level']} | "
                f"{row['cpp_check']} | {row['compile']} | {row['tests']} | "
                f"{row['s1']} | {row['chunks']} | {row['seconds']} |")
    else:
        lines.extend([
            '| id | title | level | C++ | analyze | chunks | source lines | warnings |',
            '| --- | --- | --- | --- | --- | --- | --- | --- |',
        ])
        for row in rows:
            lines.append(
                f"| {row['id']} | {row['title']} | {row['level']} | "
                f"{row['cpp_check']} | {row['analyze']} | {row['chunks']} | "
                f"{row['source_lines']} | {row['warnings']} |")
    if validation_summary is not None:
        validation_statuses = validation_summary.get('statuses', {})
        validation_rate = validation_summary.get('test_failure_rate')
        lines.extend([
            '',
            '## Paired validation',
            '',
            f"- passed: {validation_statuses.get('passed', 0)}",
            f"- failed: {validation_statuses.get('failed', 0)}",
            f"- missing: {validation_statuses.get('missing', 0)}",
            f"- blocked: {validation_statuses.get('blocked', 0)}",
            f"- failure-rate denominator: {validation_summary.get('failure_rate_denominator', 0)}",
            f"- test_failure_rate: `{'null' if validation_rate is None else validation_rate}`",
            '- report: `validation/validation-report.md`',
        ])
        if validation_summary.get('error'):
            lines.append('- error: %s' % validation_summary['error'])
    lines.extend(['', '## Failures', ''])
    if failures:
        for row in failures:
            detail = row['cpp_detail'] or row['test_detail'] or row['error']
            lines.append(f"- `{row['id']}`: {detail[:800]}")
    else:
        lines.append('- none')
    lines.extend([
        '',
        '## Notes',
        '',
    ])
    if is_convert:
        lines.extend([
            '- S0 = generated target compiles with `cjpm build`.',
            '- S1 = `cjpm run` stdout matches `case.json` expected output.',
            '- `tests` is `cjpm test`; with no test cases (`TOTAL: 0`) it is recorded as `unverified`, not `passed`.',
            '- `repair_rounds` is 0 for a first-pass baseline; repairs are measured separately.',
        ])
    else:
        lines.extend([
            '- `analyze` validates parsing/splitting only; it is not a conversion success rate.',
            '- Use `--mode convert --config <config.json>` to exercise the model and compiler.',
            '- C++ self-check compiles each sample and compares stdout with `case.json`.',
        ])
    (out_root / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    payload = {
        'out': str(out_root),
        'cases': total,
        'cpp_pass': cpp_pass,
        'analyze_pass': analyze_pass,
        'compile_pass': compile_pass,
        's1_pass': s1_pass,
        'failures': len(failures),
    }
    if validation_summary is not None:
        payload['validation'] = validation_summary
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == '__main__':
    raise SystemExit(main())
