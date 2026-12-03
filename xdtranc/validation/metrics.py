"""Validation metrics.

The failure rate is defined by the acceptance contract::

    failed / (passed + failed)

``missing`` and ``blocked`` are deliberately excluded.  A zero denominator
returns ``None`` (serialised as JSON ``null``), never ``0``.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable

from .models import (
    BLOCKED,
    FAILED,
    MISSING,
    PASSED,
    REASON_LABELS,
    STATUSES,
    CaseResult,
)


def compute_metrics(results: Iterable[CaseResult]) -> Dict[str, Any]:
    results = list(results)
    counts = dict((status, 0) for status in STATUSES)
    for result in results:
        counts[result.status] += 1

    denominator = counts[PASSED] + counts[FAILED]
    failure_rate = None
    if denominator:
        failure_rate = round(counts[FAILED] / float(denominator), 4)

    reason_counter: Counter = Counter()
    for result in results:
        if result.status == PASSED:
            continue
        key = result.reason_code or result.status
        reason_counter[key] += 1
    reasons = [
        {
            'reason_code': code,
            'label': REASON_LABELS.get(code, code),
            'count': count,
        }
        for code, count in sorted(reason_counter.items(), key=lambda item: (-item[1], item[0]))
    ]

    return {
        'total': len(results),
        'statuses': counts,
        'failure_rate_denominator': denominator,
        'test_failure_rate': failure_rate,
        'failure_rate_formula': 'failed / (passed + failed); null when denominator is 0',
        'reasons': reasons,
    }
