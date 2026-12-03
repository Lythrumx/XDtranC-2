"""End-to-end validation pipeline used by the CLI and ``benchmark/run.py``."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .registry import find_target, load_case_specs, resolve_cases_root
from .report import build_payload, write_report
from .runner import CommandRunner, ascii_root, evaluate, find_cxx


def validate(
    cases_dir: str | Path,
    run_dir: str | Path,
    out_dir: str | Path,
    *,
    cxx: str | Path | None = None,
    timeout: int | None = None,
    only: list[str] | None = None,
    runner: CommandRunner | None = None,
) -> dict:
    """Validate every case in *cases_dir* against the artifacts under *run_dir*."""
    specs = load_case_specs(cases_dir)
    if only:
        wanted = set(only)
        known = {spec.id for spec in specs}
        unknown = sorted(wanted - known)
        if unknown:
            raise ValueError(f'unknown case ids: {", ".join(unknown)}')
        specs = [spec for spec in specs if spec.id in wanted]

    cases_root = resolve_cases_root(run_dir)
    cxx_path = Path(cxx) if cxx is not None else None
    if cxx_path is not None:
        cxx_path = find_cxx(str(cxx_path))

    work_root = Path(tempfile.mkdtemp(prefix='xdtranc-validation-', dir=str(ascii_root())))
    try:
        results = []
        for spec in specs:
            target, missing_reason = find_target(spec, cases_root)
            results.append(
                evaluate(
                    spec,
                    target,
                    runner=runner,
                    cxx=cxx_path,
                    work_root=work_root,
                    timeout=timeout,
                    missing_reason=missing_reason,
                )
            )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    payload = build_payload(results, cases_dir=cases_dir, run_dir=run_dir)
    write_report(out_dir, payload)
    return payload
