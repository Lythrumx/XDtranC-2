"""Case registry: discover benchmark cases and generated targets."""
from __future__ import annotations

from pathlib import Path

from .models import CaseSpec, read_json


def load_case_specs(cases_dir: str | Path, pairs_dir: str | Path | None = None) -> list[CaseSpec]:
    """Load every ``case.json`` under *cases_dir*.

    A ``benchmark/pairs/<id>.json`` file, when present, may add optional
    fields (``stdin``, ``timeout_seconds``, ``argv``, ``blocked_reason``)
    without touching the A-line-owned ``case.json``.
    """
    root = Path(cases_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f'cases directory not found: {root}')
    pairs = Path(pairs_dir).resolve() if pairs_dir is not None else root.parent / 'pairs'
    specs: list[CaseSpec] = []
    for directory in sorted(item for item in root.iterdir() if item.is_dir()):
        metadata = directory / 'case.json'
        if not metadata.is_file():
            continue
        data = read_json(metadata)
        case_id = str(data.get('id') or directory.name)
        overlay: dict = {}
        pair_file = pairs / f'{case_id}.json'
        if pair_file.is_file():
            overlay = read_json(pair_file)
        specs.append(CaseSpec.from_metadata(directory, data, overlay))
    return specs


def resolve_cases_root(run_dir: str | Path) -> Path:
    """Accept either a run directory (``<run>/_work/cases``) or the cases dir."""
    root = Path(run_dir).resolve()
    nested = root / '_work' / 'cases'
    if nested.is_dir():
        return nested
    if root.is_dir() and root.name.lower() == 'cases':
        return root
    if root.is_dir():
        for child in root.iterdir():
            if child.is_dir() and (child / 'target').is_dir():
                return root
    return nested


def find_target(spec: CaseSpec, cases_root: str | Path) -> tuple[Path | None, str]:
    """Return ``(target_dir, missing_reason)`` for one case."""
    target = Path(cases_root).resolve() / spec.id / 'target'
    if (target / 'src').is_dir():
        return target, ''
    if target.is_dir():
        return None, 'target_dir_without_src'
    return None, 'no_generated_target'


def collect_targets(specs: list[CaseSpec], cases_root: str | Path) -> dict[str, tuple[Path | None, str]]:
    return {spec.id: find_target(spec, cases_root) for spec in specs}
