"""Case discovery and pairing registry.

``case.json`` stays the single source of truth for the existing fields.
Optional pairing data lives in ``benchmark/pairs/<case-id>.json`` so the
frozen case files do not need to be edited.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

from .models import (
    REASON_INCOMPLETE_TARGET,
    REASON_MISSING_CASE_JSON,
    REASON_MISSING_TARGET,
    CaseSpec,
)


@dataclass
class CasePlan:
    """One case bound to the generated target it should be validated against."""

    spec: CaseSpec
    case_dir: Optional[Path]
    target: Optional[Path]
    missing_reason: str = ''

    @property
    def case_id(self) -> str:
        return self.spec.case_id


def _is_case_root(path: Path) -> bool:
    if not path.is_dir():
        return False
    for child in path.iterdir():
        if child.is_dir() and (
            (child / 'target').is_dir() or (child / 'case.json').is_file()
        ):
            return True
    return False


def resolve_run_cases(run_dir: Path) -> Path:
    """Accept either a run root, a ``_work`` directory or ``_work/cases``.

    The command line documents ``--run benchmark/fixtures/convert-smoke`` and
    also allows ``--run .../_work/cases``.  This helper removes the ambiguity
    without guessing beyond the documented layouts.
    """
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise ValueError('run directory does not exist: %s' % run_dir)
    direct = run_dir / '_work' / 'cases'
    if direct.is_dir():
        return direct
    nested = run_dir / 'cases'
    if nested.is_dir() and _is_case_root(nested):
        return nested
    if _is_case_root(run_dir):
        return run_dir
    # The directory layout exists but no case has a target yet (a failed
    # convert).  Returning it still lets the report mark every case missing.
    if nested.is_dir():
        return nested
    return run_dir


def load_specs(cases_dir: Path, pairs_dir: Optional[Path] = None) -> List[CaseSpec]:
    """Read every case directory and merge optional pair definitions."""
    cases_dir = Path(cases_dir)
    if not cases_dir.is_dir():
        raise ValueError('cases directory does not exist: %s' % cases_dir)
    if pairs_dir is None:
        pairs_dir = cases_dir.parent / 'pairs'
    pairs_dir = Path(pairs_dir)

    specs: List[CaseSpec] = []
    for directory in sorted(path for path in cases_dir.iterdir() if path.is_dir()):
        case_json = directory / 'case.json'
        if not case_json.is_file():
            specs.append(CaseSpec(
                case_id=directory.name,
                case_dir=directory,
                missing_reason=REASON_MISSING_CASE_JSON,
            ))
            continue
        spec = CaseSpec.load(case_json)
        pair_path = pairs_dir / (spec.case_id + '.json')
        if pair_path.is_file():
            pair = json.loads(pair_path.read_text(encoding='utf-8-sig'))
            spec.apply_pair(pair, pair_path)
        specs.append(spec)
    return specs


def _target_for(cases_root: Path, spec: CaseSpec) -> Path:
    candidates = [cases_root / spec.case_id / 'target']
    if spec.case_dir is not None and spec.case_dir.name != spec.case_id:
        candidates.append(cases_root / spec.case_dir.name / 'target')
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def _target_problem(target: Path) -> str:
    if not (target / 'cjpm.toml').is_file():
        return REASON_INCOMPLETE_TARGET
    src = target / 'src'
    if not src.is_dir() or not any(src.glob('*.cj')):
        return REASON_INCOMPLETE_TARGET
    return ''


def build_plans(specs: Iterable[CaseSpec], cases_root: Path) -> List[CasePlan]:
    """Bind specs to targets, recording why a target cannot be used."""
    cases_root = Path(cases_root)
    plans: List[CasePlan] = []
    for spec in specs:
        if spec.missing_reason:
            plans.append(CasePlan(spec, spec.case_dir, None, spec.missing_reason))
            continue
        if spec.case_dir is None or not (spec.case_dir / 'case.json').is_file():
            plans.append(CasePlan(spec, spec.case_dir, None, REASON_MISSING_CASE_JSON))
            continue
        target = _target_for(cases_root, spec)
        if not target.is_dir():
            plans.append(CasePlan(spec, spec.case_dir, None, REASON_MISSING_TARGET))
            continue
        problem = _target_problem(target)
        if problem:
            plans.append(CasePlan(spec, spec.case_dir, target, problem))
            continue
        plans.append(CasePlan(spec, spec.case_dir, target))
    return plans
