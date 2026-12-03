"""CLI: ``python -m xdtranc.frontend --root <project>``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .clang_frontend import FrontendError, analyze_project


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='python -m xdtranc.frontend',
        description='Build project-model.json from compile_commands.json and Clang AST.',
    )
    parser.add_argument('--root', required=True, help='C++ project root')
    parser.add_argument('--compile-commands', default=None,
                        help='path to compile_commands.json (default: search root/build)')
    parser.add_argument('--output', default=None,
                        help='output path (default: <root>/project-model.json)')
    parser.add_argument('--clang', default=None, help='clang++ executable')
    parser.add_argument('--fallback', choices=('heuristic', 'error'), default='heuristic',
                        help='behavior when Clang or the compilation database is missing')
    parser.add_argument('--timeout', type=int, default=180, help='per-TU clang timeout in seconds')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    output = Path(args.output) if args.output else root / 'project-model.json'
    if not output.is_absolute():
        output = Path.cwd() / output
    try:
        model = analyze_project(
            root,
            compile_commands=args.compile_commands,
            clang=args.clang,
            fallback=args.fallback,
            timeout=args.timeout,
        )
    except FrontendError as exc:
        print(f'frontend error: {exc}', file=sys.stderr)
        return 2

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding='utf-8')
    if not args.quiet:
        print(json.dumps({
            'output': str(output),
            'frontend': model['frontend']['name'],
            'fallback': model['frontend']['fallback'],
            'reason': model['frontend'].get('reason'),
            'stats': model['stats'],
        }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
