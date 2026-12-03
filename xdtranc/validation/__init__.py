"""Pairing validator for the XDtranC benchmark.

Public entry point::

    python -m xdtranc.validation --cases benchmark/cases \
        --run outputs/benchmark/convert-full \
        --out outputs/benchmark/validation-full
"""
from .models import STATUSES, CaseResult, CaseSpec
from .pipeline import validate
from .registry import find_target, load_case_specs, resolve_cases_root
from .runner import SubprocessRunner, evaluate, normalize, strip_ansi
from .metrics import summarize

__all__ = [
    'STATUSES',
    'CaseResult',
    'CaseSpec',
    'SubprocessRunner',
    'evaluate',
    'find_target',
    'load_case_specs',
    'normalize',
    'resolve_cases_root',
    'strip_ansi',
    'summarize',
    'validate',
]
