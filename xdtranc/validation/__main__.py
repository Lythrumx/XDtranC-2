"""CLI: ``python -m xdtranc.validation``."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .pipeline import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='C++/Cangjie paired validation')
    parser.add_argument('--cases', default='benchmark/cases', help='benchmark case directory')
    parser.add_argument('--run', required=True,
                        help='run directory containing _work/cases/<id>/target (or the cases dir)')
    parser.add_argument('--out', required=True, help='report output directory')
    parser.add_argument('--cxx', default=None, help='C++ compiler path')
    parser.add_argument('--timeout', type=int, default=None, help='per-command timeout in seconds')
    parser.add_argument('--only', action='append', default=None, help='validate only these case ids')
    args = parser.parse_args(argv)

    payload = validate(
        Path(args.cases),
        Path(args.run),
        Path(args.out),
        cxx=args.cxx,
        timeout=args.timeout,
        only=args.only,
    )
    print(json.dumps(payload['summary'], ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
