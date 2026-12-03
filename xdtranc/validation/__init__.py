"""Paired validation pipeline for XDtranC benchmarks.

The package answers one question only: did the generated Cangjie program
reproduce the observable behaviour of the original C++ program for the same
input?  It deliberately does not treat ``cjpm test`` exit codes as evidence.
"""

from .models import (
    BLOCKED,
    FAILED,
    MISSING,
    PASSED,
    STATUSES,
    CaseResult,
    CaseSpec,
    CommandResult,
)
from .registry import CasePlan, build_plans, load_specs, resolve_run_cases
from .runner import Validator, clean_cangjie_stdout, normalize_text
from .metrics import compute_metrics
from .report import build_report, run_validation, write_markdown, write_report

__all__ = [
    'BLOCKED',
    'FAILED',
    'MISSING',
    'PASSED',
    'STATUSES',
    'CaseResult',
    'CaseSpec',
    'CommandResult',
    'CasePlan',
    'build_plans',
    'load_specs',
    'resolve_run_cases',
    'Validator',
    'clean_cangjie_stdout',
    'normalize_text',
    'compute_metrics',
    'build_report',
    'run_validation',
    'write_markdown',
    'write_report',
]
