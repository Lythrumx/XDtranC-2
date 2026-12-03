"""Render ``validation-report.json`` and ``validation-report.md``."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .metrics import summarize
from .models import CaseResult


def build_payload(
    results: list[CaseResult],
    *,
    cases_dir: str | Path,
    run_dir: str | Path,
) -> dict:
    return {
        'schema_version': 1,
        'generated_at': datetime.now().isoformat(timespec='seconds'),
        'formal_acceptance': False,
        'cases_dir': str(cases_dir),
        'run_dir': str(run_dir),
        'summary': summarize(results),
        'results': [result.to_dict() for result in results],
    }


def write_report(out_dir: str | Path, payload: dict) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / 'validation-report.json'
    md_path = out / 'validation-report.md'
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    md_path.write_text(render_markdown(payload), encoding='utf-8')
    return json_path, md_path


def render_markdown(payload: dict) -> str:
    summary = payload['summary']
    lines = [
        '# XDtranC 配对验证报告',
        '',
        f"- 生成时间：{payload.get('generated_at', '')}",
        f"- 用例目录：`{payload.get('cases_dir', '')}`",
        f"- 运行产物：`{payload.get('run_dir', '')}`",
        f"- 正式验收：`{str(payload.get('formal_acceptance', False)).lower()}`",
        '',
        '## 汇总',
        '',
        '| 状态 | 数量 |',
        '| --- | --- |',
        f"| passed | {summary['passed']} |",
        f"| failed | {summary['failed']} |",
        f"| missing | {summary['missing']} |",
        f"| blocked | {summary['blocked']} |",
        f"| total | {summary['total']} |",
        '',
        f"- 失败率分母（passed + failed）：{summary['denominator']}",
        f"- test_failure_rate：`{summary['test_failure_rate'] if summary['test_failure_rate'] is not None else 'null'}`",
        '',
        '> 口径：`failed / (passed + failed)`；分母为 0 时输出 `null`，'
        '`missing`/`blocked` 不计入分母。未实际运行并比较通过的一律不算 `passed`。',
        '',
        '## 用例',
        '',
        '| 用例 | 状态 | 原因 | C++ exit | 仓颉 exit | stdout 一致 |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    for result in payload['results']:
        compared = result.get('compared') or {}
        cpp = result.get('cpp') or {}
        cangjie = result.get('cangjie') or {}
        cpp_exit = cpp.get('exit', cpp.get('compile', {}).get('exit', ''))
        cj_exit = cangjie.get('exit', cangjie.get('build', {}).get('exit', ''))
        match = compared.get('stdout_match')
        match_text = '' if match is None else ('yes' if match else 'no')
        lines.append(
            f"| {result['case_id']} | {result['status']} | {result.get('reason', '')} | "
            f"{cpp_exit} | {cj_exit} | {match_text} |"
        )
    lines.extend(['', '## 无法判定的原因', ''])
    reasons = summary.get('by_reason') or {}
    if reasons:
        for reason, count in reasons.items():
            lines.append(f'- `{reason}`: {count}')
    else:
        lines.append('- none')
    return '\n'.join(lines) + '\n'
