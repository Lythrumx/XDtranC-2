"""Aggregate four-state validation results.

``test_failure_rate = failed / (passed + failed)``.  ``missing``/``blocked``
are excluded from the denominator; a zero denominator means ``None`` (never 0).
"""
from __future__ import annotations

from collections import Counter

from .models import STATUSES, CaseResult


def summarize(results: list[CaseResult]) -> dict:
    counts = Counter(result.status for result in results)
    tally = {status: counts.get(status, 0) for status in STATUSES}
    denominator = tally['passed'] + tally['failed']
    rate = None if denominator == 0 else round(tally['failed'] / denominator, 4)
    by_reason = Counter(
        result.reason or result.status
        for result in results
        if result.status in ('failed', 'blocked', 'missing')
    )
    return {
        'total': len(results),
        'passed': tally['passed'],
        'failed': tally['failed'],
        'missing': tally['missing'],
        'blocked': tally['blocked'],
        'denominator': denominator,
        'test_failure_rate': rate,
        'formal_acceptance': False,
        'by_reason': dict(sorted(by_reason.items())),
    }
