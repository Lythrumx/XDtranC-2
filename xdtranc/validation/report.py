"""JSON and Markdown report writers for the validation pipeline."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from .metrics import compute_metrics
from .models import BLOCKED, FAILED, MISSING, PASSED, STATUSES, CaseResult

STATUS_LABELS = {
    PASSED: '通过',
    FAILED: '失败',
    MISSING: '缺失',
    BLOCKED: '阻断',
}


def build_report(results: Iterable[CaseResult],
                 cases_dir: Any,
                 run_dir: Any,
                 toolchain: Optional[Dict[str, Any]] = None,
                 generated_at: Optional[str] = None) -> Dict[str, Any]:
    results = list(results)
    return {
        'schema_version': 1,
        'generated_at': generated_at or datetime.now().isoformat(timespec='seconds'),
        'formal_acceptance': False,
        'cases_dir': str(cases_dir),
        'run_dir': str(run_dir),
        'status_definitions': {
            PASSED: '实际运行，stdout 与退出码一致',
            FAILED: '实际运行，stdout 或退出码不一致',
            MISSING: '没有配对定义，或没有生成产物',
            BLOCKED: '工具缺失、超时或构建阻断，无法判定',
        },
        'toolchain': toolchain or {},
        'summary': compute_metrics(results),
        'cases': [result.to_dict() for result in results],
        'notes': [
            'cjpm test 的退出码不代表测试通过：生成项目没有测试用例时它仍返回 0（TOTAL: 0）。',
            '本报告只在仓颉程序实际运行并与 C++ 基线比较后判定 passed。',
            'formal_acceptance 固定为 false，正式验收需要更多证据。',
        ],
    }


def _short(value: Any, limit: int = 80) -> str:
    text = '-' if value is None else str(value)
    text = text.replace('\n', '\\n').replace('|', '\\|')
    if len(text) > limit:
        return text[:limit - 3] + '...'
    return text


def _cell(value: Any, limit: int = 120) -> str:
    return _short(value, limit)


def render_markdown(report: Dict[str, Any]) -> str:
    summary = report.get('summary', {})
    statuses = summary.get('statuses', {})
    rate = summary.get('test_failure_rate')
    rate_text = 'null（分母为 0）' if rate is None else ('%.4f' % rate)
    lines = [
        '# XDtranC 配对验证报告',
        '',
        '- 生成时间：%s' % report.get('generated_at'),
        '- 用例目录：`%s`' % report.get('cases_dir'),
        '- 运行目录：`%s`' % report.get('run_dir'),
        '- `formal_acceptance`: **false**',
        '',
        '## 汇总',
        '',
        '| 指标 | 值 |',
        '| --- | --- |',
        '| 用例总数 | %s |' % summary.get('total', 0),
        '| passed | %s |' % statuses.get(PASSED, 0),
        '| failed | %s |' % statuses.get(FAILED, 0),
        '| missing | %s |' % statuses.get(MISSING, 0),
        '| blocked | %s |' % statuses.get(BLOCKED, 0),
        '| 失败率分母（passed + failed） | %s |' % summary.get('failure_rate_denominator', 0),
        '| `test_failure_rate` | %s |' % rate_text,
        '',
        '失败率公式：`failed / (passed + failed)`；分母为 0 时为 `null`，不是 0。',
        '',
        '## 工具链',
        '',
    ]
    toolchain = report.get('toolchain') or {}
    if toolchain:
        lines.extend([
            '| 工具 | 路径/版本 |',
            '| --- | --- |',
        ])
        for key in ('cxx', 'cjpm', 'cangjie_home', 'python'):
            if key in toolchain:
                lines.append('| %s | `%s` |' % (key, toolchain.get(key)))
    else:
        lines.append('- 未记录')
    lines.extend([
        '',
        '## 逐例结果',
        '',
        '| 用例 | 状态 | 原因码 | C++ exit | 仓颉 exit | stdout 一致 | 说明 |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ])
    for case in report.get('cases', []):
        compared = case.get('compared') or {}
        cpp = case.get('cpp') or {}
        cangjie = case.get('cangjie') or {}
        match = compared.get('stdout_match')
        match_text = '是' if match is True else ('否' if match is False else '-')
        lines.append('| %s | %s | %s | %s | %s | %s | %s |' % (
            case.get('case_id'),
            case.get('status'),
            _cell(case.get('reason_code')),
            _cell(cpp.get('exit_code', '-')),
            _cell(cangjie.get('exit_code', '-')),
            match_text,
            _cell(case.get('reason'), 90),
        ))
    lines.extend([
        '',
        '## 失败原因聚合',
        '',
    ])
    reasons = summary.get('reasons') or []
    if reasons:
        lines.extend([
            '| 原因码 | 说明 | 数量 |',
            '| --- | --- | --- |',
        ])
        for item in reasons:
            lines.append('| %s | %s | %s |' % (
                item.get('reason_code'), item.get('label'), item.get('count')))
    else:
        lines.append('- 无（所有用例均为 passed）')
    lines.extend([
        '',
        '## 复算方法',
        '',
        '1. 读 `validation-report.json` 的 `cases` 数组，按 `status` 统计四态。',
        '2. 只把 `status` 为 `passed` 或 `failed` 的用例计入分母。',
        '3. 用 `failed / (passed + failed)` 复算 `test_failure_rate`；分母为 0 时结果应为 `null`。',
        '4. 抽查任一 `passed` 用例的 `cpp.stdout`、`cangjie.stdout` 与两边 `exit_code`，确认是实际运行结果而不是退出码推断。',
        '',
        '## 约定',
        '',
        '- `missing`：没有配对定义或没有 `_work/cases/<case>/target`。',
        '- `blocked`：`clang++`/`cjpm` 缺失、编译失败、运行超时等无法判定的情况。',
        '- `failed`：仓颉程序实际运行完成，但 stdout 或退出码与 C++ 基线不一致。',
        '- `cjpm test` 的退出码不作为测试通过证据；生成项目没有测试用例时会输出 `TOTAL: 0` 并返回 0。',
        '',
    ])
    return '\n'.join(lines)


def write_markdown(report: Dict[str, Any], path: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding='utf-8')
    return path


def write_report(report: Dict[str, Any], out_dir: Any) -> Dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / 'validation-report.json'
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    md_path = write_markdown(report, out_dir / 'validation-report.md')
    return {'json': json_path, 'markdown': md_path}


def run_validation(cases_dir: Any,
                   run_dir: Any,
                   out_dir: Any,
                   cxx: Optional[Any] = None,
                   cjpm: Optional[Any] = None,
                   pairs_dir: Optional[Any] = None,
                   timeout_seconds: float = 120.0,
                   cangjie_home: Optional[Any] = None,
                   executor: Optional[Any] = None) -> Dict[str, Any]:
    """Convenience entry point shared by the CLI and benchmark/run.py."""
    from .registry import build_plans, load_specs, resolve_run_cases
    from .runner import Validator

    specs = load_specs(Path(cases_dir), Path(pairs_dir) if pairs_dir else None)
    cases_root = resolve_run_cases(Path(run_dir))
    plans = build_plans(specs, cases_root)
    validator = Validator(
        executor=executor,
        cxx=cxx,
        cjpm=cjpm,
        timeout_seconds=timeout_seconds,
        cangjie_home=cangjie_home,
    )
    results = validator.validate_all(plans)
    report = build_report(
        results,
        cases_dir=Path(cases_dir).resolve(),
        run_dir=Path(run_dir).resolve(),
        toolchain=validator.toolchain(),
    )
    report['resolved_cases_root'] = str(cases_root.resolve())
    paths = write_report(report, out_dir)
    return {
        'report': report,
        'paths': dict((key, str(value)) for key, value in paths.items()),
        'summary': report['summary'],
    }
