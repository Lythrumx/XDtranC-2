"""CLI: ``python -m xdtranc.validation``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .report import run_validation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m xdtranc.validation',
        description='Run paired C++/Cangjie validation for benchmark cases.',
    )
    parser.add_argument('--cases', required=True,
                        help='benchmark cases directory (contains */case.json)')
    parser.add_argument('--run', required=True,
                        help='run root, _work directory, or _work/cases directory')
    parser.add_argument('--out', required=True,
                        help='output directory for validation-report.json/.md')
    parser.add_argument('--pairs', default=None,
                        help='pair definitions directory (default: <cases>/../pairs)')
    parser.add_argument('--cxx', default=None,
                        help='clang++ path; defaults to PATH/LLVM lookup')
    parser.add_argument('--cjpm', default=None,
                        help='cjpm path; defaults to PATH/CANGJIE_HOME lookup')
    parser.add_argument('--cangjie-home', default=None,
                        help='Cangjie SDK root (default: CANGJIE_HOME or D:\\Cangjie\\1.0.6\\cangjie)')
    parser.add_argument('--timeout', type=float, default=120.0,
                        help='default per-command timeout in seconds (default: 120)')
    parser.add_argument('--fail-on-failed', action='store_true',
                        help='exit 1 when any case status is failed')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        outcome = run_validation(
            cases_dir=Path(args.cases),
            run_dir=Path(args.run),
            out_dir=Path(args.out),
            cxx=args.cxx,
            cjpm=args.cjpm,
            pairs_dir=Path(args.pairs) if args.pairs else None,
            timeout_seconds=args.timeout,
            cangjie_home=Path(args.cangjie_home) if args.cangjie_home else None,
        )
    except (OSError, ValueError) as exc:
        print('validation failed: %s' % exc, file=sys.stderr)
        return 2

    summary = outcome['summary']
    print(json.dumps({
        'json': outcome['paths']['json'],
        'markdown': outcome['paths']['markdown'],
        'total': summary['total'],
        'statuses': summary['statuses'],
        'failure_rate_denominator': summary['failure_rate_denominator'],
        'test_failure_rate': summary['test_failure_rate'],
        'formal_acceptance': outcome['report']['formal_acceptance'],
    }, ensure_ascii=False, indent=2))
    if args.fail_on_failed and summary['statuses']['failed']:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
