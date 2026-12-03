"""Unit tests for the paired validation pipeline.

Every test uses the injectable executor, so no C++ compiler or Cangjie SDK is
required.  The fake executor records calls and returns scripted results.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xdtranc.validation.metrics import compute_metrics
from xdtranc.validation.models import (
    BLOCKED,
    FAILED,
    MISSING,
    PASSED,
    CaseResult,
    CaseSpec,
    CommandResult,
)
from xdtranc.validation.registry import build_plans, load_specs, resolve_run_cases
from xdtranc.validation.report import build_report, render_markdown, write_report
from xdtranc.validation.runner import (
    Validator,
    clean_cangjie_stdout,
    normalize_text,
)


class FakeExecutor:
    """Scriptable stand-in for SubprocessExecutor."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def __call__(self, argv, cwd, stdin_text='', timeout=120.0, env=None):
        argv = [str(part) for part in argv]
        self.calls.append({
            'argv': argv,
            'cwd': str(cwd),
            'stdin': stdin_text,
            'timeout': timeout,
            'env': env,
        })
        result = self.handler(argv, cwd, stdin_text, timeout)
        if isinstance(result, CommandResult):
            if result.argv == []:
                result.argv = argv
            if not result.cwd:
                result.cwd = str(cwd)
            return result
        return CommandResult(
            argv=argv,
            cwd=str(cwd),
            **_normalise_result(result)
        )


def _normalise_result(result):
    if result is None:
        return {}
    return dict(result)


def make_workspace(base, case_id='01_sum_loop', expected='5050\n',
                   with_target=True, with_case_json=True):
    cases_dir = base / 'cases'
    case_dir = cases_dir / case_id
    case_dir.mkdir(parents=True)
    if with_case_json:
        (case_dir / 'case.json').write_text(json.dumps({
            'id': case_id,
            'title': 'sum',
            'level': 'basic',
            'features': ['loop'],
            'sources': ['main.cpp'],
            'include_dirs': [],
            'expected': expected,
            'argv': [],
        }, ensure_ascii=False), encoding='utf-8')
        (case_dir / 'main.cpp').write_text('int main(){return 0;}\n', encoding='utf-8')
    run_root = base / 'run'
    run_root.mkdir(parents=True, exist_ok=True)
    target = run_root / '_work' / 'cases' / case_id / 'target'
    if with_target:
        (target / 'src').mkdir(parents=True)
        (target / 'cjpm.toml').write_text('[package]\n  name = "migration"\n', encoding='utf-8')
        (target / 'src' / 'chunk_0001.cj').write_text('package migration\n', encoding='utf-8')
    return cases_dir, run_root, target


def default_handler(cpp_stdout='5050\n', cpp_exit=0, cj_stdout='5050\n',
                    cj_exit=0, cj_stderr='', compile_exit=0, compile_stderr=''):
    def handler(argv, cwd, stdin_text, timeout):
        if argv[0] == 'clang++':
            return {'exit_code': compile_exit, 'stderr': compile_stderr}
        if argv[0].endswith('.exe') or 'case.exe' in argv[0]:
            return {'exit_code': cpp_exit, 'stdout': cpp_stdout}
        if argv[0] == 'cjpm':
            return {'exit_code': cj_exit, 'stdout': cj_stdout, 'stderr': cj_stderr}
        return {'exit_code': 127, 'stderr': 'unexpected command'}
    return handler


def validate_one(base, handler, **kwargs):
    cases_dir, run_root, target = make_workspace(base, **kwargs)
    specs = load_specs(cases_dir)
    plans = build_plans(specs, resolve_run_cases(run_root))
    executor = FakeExecutor(handler)
    validator = Validator(executor=executor, cxx='clang++', cjpm='cjpm')
    return validator.validate(plans[0]), executor, target


class CleanupTests(unittest.TestCase):
    def test_strip_ansi_and_trailer(self):
        raw = '\x1b[32m42\x1b[0m\ncjpm run finished\n'
        self.assertEqual(clean_cangjie_stdout(raw), '42')

    def test_strip_trailer_with_crlf_and_blank_tail(self):
        raw = 'a\r\nb\r\ncjpm run finished\r\n\r\n'
        self.assertEqual(clean_cangjie_stdout(raw), 'a\nb')

    def test_program_output_named_like_trailer_is_kept(self):
        raw = 'cjpm run finished\nreal output\n'
        self.assertEqual(clean_cangjie_stdout(raw), 'cjpm run finished\nreal output')

    def test_normalize_text(self):
        self.assertEqual(normalize_text('a\r\nb\r\n\r\n'), 'a\nb')


class FourStateTests(unittest.TestCase):
    def test_passed_requires_actual_run_and_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, executor, _ = validate_one(Path(tmp), default_handler())
            self.assertEqual(result.status, PASSED)
            self.assertTrue(result.compared['stdout_match'])
            self.assertTrue(result.compared['exit_match'])
            self.assertEqual(executor.calls[0]['argv'][0], 'clang++')
            self.assertIn('case.exe', executor.calls[1]['argv'][0])
            self.assertEqual(executor.calls[2]['argv'][0], 'cjpm')

    def test_failed_on_stdout_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = validate_one(
                Path(tmp), default_handler(cj_stdout='5051\n'))
            self.assertEqual(result.status, FAILED)
            self.assertEqual(result.reason_code, 'output_mismatch')

    def test_failed_on_exit_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = validate_one(
                Path(tmp), default_handler(cj_exit=3))
            self.assertEqual(result.status, FAILED)
            self.assertEqual(result.reason_code, 'exit_code_mismatch')

    def test_missing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, executor, _ = validate_one(
                Path(tmp), default_handler(), with_target=False)
            self.assertEqual(result.status, MISSING)
            self.assertEqual(result.reason_code, 'missing_target')
            self.assertEqual(executor.calls, [])

    def test_missing_case_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases_dir = base / 'cases' / 'broken'
            cases_dir.mkdir(parents=True)
            specs = load_specs(base / 'cases')
            plans = build_plans(specs, base / 'run' / '_work' / 'cases')
            self.assertEqual(plans[0].missing_reason, 'missing_case_json')

    def test_blocked_when_tools_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases_dir, run_root, _ = make_workspace(Path(tmp))
            plans = build_plans(load_specs(cases_dir), resolve_run_cases(run_root))
            with patch('xdtranc.validation.runner.find_cxx', return_value=None), \
                    patch('xdtranc.validation.runner.find_cjpm', return_value=None):
                validator = Validator(executor=FakeExecutor(default_handler()))
            result = validator.validate(plans[0])
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'tool_missing')

    def test_timeout_is_blocked_not_failed(self):
        def handler(argv, cwd, stdin_text, timeout):
            if argv[0] == 'clang++':
                return {'exit_code': 0}
            if 'case.exe' in argv[0]:
                return {'exit_code': 0, 'stdout': '5050\n'}
            return {'timed_out': True, 'error': 'timeout'}

        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = validate_one(Path(tmp), handler)
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'cangjie_timeout')

    def test_cpp_baseline_mismatch_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, executor, _ = validate_one(
                Path(tmp), default_handler(cpp_stdout='999\n'))
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'cpp_baseline_mismatch')
            self.assertFalse(any(call['argv'][0] == 'cjpm' for call in executor.calls))

    def test_cpp_compile_failure_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = validate_one(
                Path(tmp), default_handler(compile_exit=1, compile_stderr='error: bad'))
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'cpp_compile_failed')

    def test_cangjie_build_failure_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = validate_one(
                Path(tmp),
                default_handler(cj_exit=1, cj_stdout='', cj_stderr='error: x'),
            )
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'cangjie_build_failed')

    def test_spec_blocked_reason_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases_dir, run_root, _ = make_workspace(Path(tmp))
            pair_dir = cases_dir.parent / 'pairs'
            pair_dir.mkdir()
            (pair_dir / '01_sum_loop.json').write_text(json.dumps({
                'blocked_reason': 'needs interactive stdin',
            }), encoding='utf-8')
            specs = load_specs(cases_dir)
            plans = build_plans(specs, resolve_run_cases(run_root))
            result = Validator(
                executor=FakeExecutor(default_handler()),
                cxx='clang++', cjpm='cjpm').validate(plans[0])
            self.assertEqual(result.status, BLOCKED)
            self.assertEqual(result.reason_code, 'blocked_by_spec')


class InjectionTests(unittest.TestCase):
    def test_argv_stdin_and_env_are_forwarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases_dir, run_root, target = make_workspace(base)
            pair_dir = cases_dir.parent / 'pairs'
            pair_dir.mkdir()
            (pair_dir / '01_sum_loop.json').write_text(json.dumps({
                'stdin': 'input\n',
                'argv': ['a', 'b'],
                'timeout_seconds': 7,
            }), encoding='utf-8')
            specs = load_specs(cases_dir)
            plans = build_plans(specs, resolve_run_cases(run_root))
            executor = FakeExecutor(default_handler())
            result = Validator(
                executor=executor, cxx='clang++', cjpm='cjpm').validate(plans[0])

            self.assertEqual(result.status, PASSED)
            cpp_run = [call for call in executor.calls if 'case.exe' in call['argv'][0]][0]
            self.assertEqual(cpp_run['argv'][-2:], ['a', 'b'])
            self.assertEqual(cpp_run['stdin'], 'input\n')
            cj_run = [call for call in executor.calls if call['argv'][0] == 'cjpm'][0]
            self.assertEqual(cj_run['argv'], ['cjpm', 'run', '--', 'a', 'b'])
            self.assertEqual(cj_run['stdin'], 'input\n')
            self.assertEqual(cj_run['timeout'], 7.0)
            self.assertEqual(cj_run['cwd'], str(target))
            self.assertIsNotNone(cj_run['env'])

    def test_include_dirs_are_passed_to_clang(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases_dir, run_root, _ = make_workspace(base)
            metadata = json.loads((cases_dir / '01_sum_loop' / 'case.json').read_text(encoding='utf-8'))
            metadata['include_dirs'] = ['include']
            (cases_dir / '01_sum_loop' / 'case.json').write_text(
                json.dumps(metadata), encoding='utf-8')
            specs = load_specs(cases_dir)
            plans = build_plans(specs, resolve_run_cases(run_root))
            executor = FakeExecutor(default_handler())
            Validator(executor=executor, cxx='clang++', cjpm='cjpm').validate(plans[0])
            compile_call = [call for call in executor.calls if call['argv'][0] == 'clang++'][0]
            self.assertIn('-I%s' % (cases_dir / '01_sum_loop' / 'include').resolve(),
                          compile_call['argv'])
            self.assertIn('-std=c++17', compile_call['argv'])


class MetricsTests(unittest.TestCase):
    def test_zero_denominator_returns_null(self):
        results = [
            CaseResult('a', MISSING, 'missing_target'),
            CaseResult('b', BLOCKED, 'tool_missing'),
        ]
        metrics = compute_metrics(results)
        self.assertEqual(metrics['failure_rate_denominator'], 0)
        self.assertIsNone(metrics['test_failure_rate'])

    def test_failure_rate_uses_only_passed_and_failed(self):
        results = [
            CaseResult('a', PASSED),
            CaseResult('b', FAILED, 'output_mismatch'),
            CaseResult('c', BLOCKED, 'tool_missing'),
            CaseResult('d', MISSING, 'missing_target'),
        ]
        metrics = compute_metrics(results)
        self.assertEqual(metrics['failure_rate_denominator'], 2)
        self.assertEqual(metrics['test_failure_rate'], 0.5)
        self.assertEqual(metrics['reasons'][0]['count'], 1)

    def test_report_keeps_formal_acceptance_false(self):
        report = build_report([], 'cases', 'run')
        self.assertFalse(report['formal_acceptance'])
        markdown = render_markdown(report)
        self.assertIn('formal_acceptance', markdown)
        self.assertIn('null（分母为 0）', markdown)


class ReportWriterTests(unittest.TestCase):
    def test_write_report_creates_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = [CaseResult('a', FAILED, 'output_mismatch', 'mismatch')]
            report = build_report(results, 'cases', 'run')
            paths = write_report(report, tmp)
            self.assertTrue(paths['json'].is_file())
            self.assertTrue(paths['markdown'].is_file())
            payload = json.loads(paths['json'].read_text(encoding='utf-8'))
            self.assertFalse(payload['formal_acceptance'])
            self.assertEqual(payload['cases'][0]['status'], 'failed')


class RegistryTests(unittest.TestCase):
    def test_run_dir_can_point_directly_at_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases = base / '_work' / 'cases'
            (cases / '01_sum_loop' / 'target' / 'src').mkdir(parents=True)
            self.assertEqual(resolve_run_cases(cases), cases)

    def test_run_dir_can_point_at_work_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases = base / '_work' / 'cases'
            (cases / '01_sum_loop' / 'target' / 'src').mkdir(parents=True)
            self.assertEqual(resolve_run_cases(base), cases)

    def test_incomplete_target_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cases_dir, run_root, target = make_workspace(base)
            (target / 'cjpm.toml').unlink()
            plans = build_plans(load_specs(cases_dir), resolve_run_cases(run_root))
            self.assertEqual(plans[0].missing_reason, 'incomplete_target')


if __name__ == '__main__':
    unittest.main()
