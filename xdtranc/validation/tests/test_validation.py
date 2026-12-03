"""Unit tests for the pairing validator (no real clang/cjpm required)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from xdtranc.validation.metrics import summarize
from xdtranc.validation.models import CaseResult, CaseSpec
from xdtranc.validation.registry import find_target, load_case_specs, resolve_cases_root
from xdtranc.validation.report import build_payload, render_markdown
from xdtranc.validation.runner import CommandOutcome, evaluate, normalize


class FakeRunner:
    """Return scripted command outcomes and record what was executed."""

    def __init__(self, *outcomes: CommandOutcome):
        self.outcomes = list(outcomes)
        self.calls: list[tuple[tuple[str, ...], Path, int, str]] = []

    def run(self, argv, cwd, timeout, stdin=''):
        self.calls.append((tuple(argv), Path(cwd), timeout, stdin))
        if not self.outcomes:
            raise AssertionError(f'unexpected command: {argv}')
        return self.outcomes.pop(0)


def make_spec(tmp: Path, expected: str = '7\n') -> CaseSpec:
    case_dir = tmp / 'cases' / '01_demo'
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / 'main.cpp').write_text('int main(){return 0;}\n', encoding='utf-8')
    return CaseSpec(
        id='01_demo',
        title='demo',
        level='basic',
        case_dir=case_dir,
        sources=('main.cpp',),
        expected=expected,
        timeout_seconds=5,
    )


def make_target(tmp: Path) -> Path:
    target = tmp / 'run' / '_work' / 'cases' / '01_demo' / 'target'
    (target / 'src').mkdir(parents=True, exist_ok=True)
    (target / 'src' / 'chunk_0001.cj').write_text('main() {}\n', encoding='utf-8')
    (target / 'cjpm.toml').write_text('[package]\n', encoding='utf-8')
    return target


class NormalizeTests(unittest.TestCase):
    def test_strips_ansi_and_cjpm_trailer(self):
        raw = '\x1b[0m7\x1b[0m\ncjpm run finished\n'
        self.assertEqual(normalize(raw), '7')

    def test_unifies_newlines_and_trailing_newline(self):
        self.assertEqual(normalize('1\r\n2\r\n'), '1\n2')

    def test_missing_trailing_newline_is_equivalent(self):
        self.assertEqual(normalize('5050\n'), normalize('5050'))


class MetricsTests(unittest.TestCase):
    def test_four_states_and_rate(self):
        results = [
            CaseResult('a', 'passed'),
            CaseResult('b', 'failed', 'output_mismatch'),
            CaseResult('c', 'missing', 'no_generated_target'),
            CaseResult('d', 'blocked', 'build_timeout'),
        ]
        summary = summarize(results)
        self.assertEqual(summary['passed'], 1)
        self.assertEqual(summary['failed'], 1)
        self.assertEqual(summary['missing'], 1)
        self.assertEqual(summary['blocked'], 1)
        self.assertEqual(summary['denominator'], 2)
        self.assertEqual(summary['test_failure_rate'], 0.5)
        self.assertFalse(summary['formal_acceptance'])

    def test_zero_denominator_is_null_not_zero(self):
        summary = summarize([CaseResult('a', 'missing', 'no_generated_target')])
        self.assertIsNone(summary['test_failure_rate'])
        self.assertEqual(summary['denominator'], 0)

    def test_blocked_and_missing_never_enter_denominator(self):
        summary = summarize([
            CaseResult('a', 'blocked', 'timeout'),
            CaseResult('b', 'missing', 'no_generated_target'),
            CaseResult('c', 'failed', 'output_mismatch'),
        ])
        self.assertEqual(summary['denominator'], 1)
        self.assertEqual(summary['test_failure_rate'], 1.0)


class RegistryTests(unittest.TestCase):
    def test_load_specs_with_pair_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case_dir = root / 'cases' / '01_demo'
            case_dir.mkdir(parents=True)
            (case_dir / 'case.json').write_text(json.dumps({
                'id': '01_demo', 'title': 'demo', 'expected': '7\n', 'sources': ['main.cpp'],
            }), encoding='utf-8')
            pairs = root / 'pairs'
            pairs.mkdir()
            (pairs / '01_demo.json').write_text(json.dumps({
                'stdin': 'hello\n', 'timeout_seconds': 9,
            }), encoding='utf-8')
            specs = load_case_specs(root / 'cases')
            self.assertEqual(len(specs), 1)
            self.assertEqual(specs[0].stdin, 'hello\n')
            self.assertEqual(specs[0].timeout_seconds, 9)
            self.assertEqual(specs[0].expected, '7\n')

    def test_resolve_cases_root_accepts_run_dir_and_cases_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_target = Path(tmp) / '_work' / 'cases' / '01_demo' / 'target'
            case_target.mkdir(parents=True)
            self.assertEqual(resolve_cases_root(tmp), Path(tmp) / '_work' / 'cases')
            self.assertEqual(
                resolve_cases_root(Path(tmp) / '_work' / 'cases'),
                Path(tmp) / '_work' / 'cases',
            )

    def test_missing_target_reason(self):
        spec = CaseSpec('01_demo', 'demo', 'basic', Path('.'))
        target, reason = find_target(spec, Path('does-not-exist'))
        self.assertIsNone(target)
        self.assertEqual(reason, 'no_generated_target')


class EvaluateTests(unittest.TestCase):
    def _spec_and_target(self, tmp: str) -> tuple[CaseSpec, Path]:
        root = Path(tmp)
        return make_spec(root), make_target(root)

    def test_missing_target_is_missing_without_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec, _ = self._spec_and_target(tmp)
            runner = FakeRunner()
            result = evaluate(spec, None, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'missing')
            self.assertEqual(result.reason, 'no_generated_target')
            self.assertEqual(runner.calls, [])

    def test_declared_blocked_reason_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = CaseSpec('01_demo', 'demo', 'basic', Path('.'), blocked_reason='needs_ffi')
            result = evaluate(spec, Path('.'), runner=FakeRunner(), cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'blocked')
            self.assertEqual(result.reason, 'declared_blocked:needs_ffi')

    def test_cpp_compile_timeout_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(CommandOutcome(timed_out=True, error='timeout'))
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'blocked')
            self.assertEqual(result.reason, 'cpp_compile_timeout')

    def test_cpp_baseline_mismatch_is_blocked_not_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='6\n'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'blocked')
            self.assertEqual(result.reason, 'cpp_baseline_mismatch')

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_passed_only_after_real_comparison(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\ncjpm run finished\n'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'passed')
            self.assertTrue(result.compared['stdout_match'])
            self.assertTrue(result.compared['exit_match'])
            self.assertEqual(len(runner.calls), 4)

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_build_failure_is_failed(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=1, stderr="error: 'append' is not a member"),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'failed')
            self.assertEqual(result.reason, 'build_failed')
            self.assertIn('append', result.cangjie['build']['stderr'])

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_run_error_is_failed(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=-1, error='OSError: cannot execute cangjie target'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'failed')
            self.assertEqual(result.reason, 'run_error')

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_output_mismatch_is_failed(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7 2.500000\n'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'failed')
            self.assertEqual(result.reason, 'output_mismatch')
            self.assertFalse(result.compared['stdout_match'])

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_nonzero_exit_is_failed(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=3, stdout='7\n'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'failed')
            self.assertEqual(result.reason, 'nonzero_exit')

    @mock.patch('xdtranc.validation.runner.cangjie_available', return_value=True)
    def test_run_timeout_is_blocked(self, _sdk):
        with tempfile.TemporaryDirectory() as tmp:
            spec, target = self._spec_and_target(tmp)
            runner = FakeRunner(
                CommandOutcome(returncode=0),
                CommandOutcome(returncode=0, stdout='7\n'),
                CommandOutcome(returncode=0),
                CommandOutcome(timed_out=True, error='timeout after 5s'),
            )
            result = evaluate(spec, target, runner=runner, cxx=Path('C:/fake/clang++.exe'))
            self.assertEqual(result.status, 'blocked')
            self.assertEqual(result.reason, 'run_timeout')


class ReportTests(unittest.TestCase):
    def test_markdown_uses_null_for_zero_denominator(self):
        payload = build_payload(
            [CaseResult('a', 'missing', 'no_generated_target')],
            cases_dir='cases', run_dir='run',
        )
        text = render_markdown(payload)
        self.assertIn('test_failure_rate：`null`', text)
        self.assertIn('# XDtranC 配对验证报告', text)
        self.assertIn('- `no_generated_target`: 1', text)


if __name__ == '__main__':
    unittest.main()
