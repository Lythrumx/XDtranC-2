"""B6-1: rebuild the five-library acceptance summary from raw artifacts.

Every number is accompanied by its source file and field.  A missing artifact
is reported as ``missing``/``null``; it is never replaced by 0.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPLIANCE = REPO_ROOT / 'desktop' / 'config' / 'compliance.json'
DEFAULT_S0_ROOT = REPO_ROOT / 'outputs' / 'real-convert'
DEFAULT_S1_ROOT = REPO_ROOT / 'outputs' / 'validation'


def load_json(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        return json.loads(path.read_text(encoding='utf-8')), None
    except (OSError, ValueError) as error:
        return None, str(error)


def relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def pick(data: Any, dotted: str) -> Any:
    current = data
    for key in dotted.split('.'):
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


def first_metric(report: Dict[str, Any], candidates: Sequence[str]) -> Tuple[Any, Optional[str]]:
    for key in candidates:
        value = pick(report, key)
        if value is not None:
            return value, key
    return None, None


def find_report(base: Path, library_id: str) -> Optional[Path]:
    if not base.exists():
        return None
    wanted = library_id.lower()
    for path in sorted(base.rglob('*.json')):
        if wanted in relative(path).lower():
            return path
    return None


def metric(value: Any, source: Optional[str], field: Optional[str]) -> Dict[str, Any]:
    return {
        'value': value,
        'source': source,
        'field': field,
    }


def library_entry(
    policy: Dict[str, Any],
    s0_root: Path,
    s1_root: Path,
) -> Dict[str, Any]:
    library_id = str(policy.get('id') or '')
    approval_id = str(policy.get('approval_id') or 'PENDING')
    s0_path = find_report(s0_root, library_id)
    s1_path = find_report(s1_root, library_id)

    s0: Dict[str, Any] = {
        'status': 'missing',
        'report': None,
        'loc': metric(None, None, None),
        'compile_error_line_ratio': metric(None, None, None),
    }
    if s0_path:
        report, error = load_json(s0_path)
        if report is None:
            s0['status'] = 'invalid'
            s0['error'] = error
        else:
            s0['status'] = 'present'
            s0['report'] = relative(s0_path)
            loc, loc_field = first_metric(
                report,
                ('source_lines', 'total_lines', 'loc', 'metrics.source_lines', 'summary.source_lines'),
            )
            ratio, ratio_field = first_metric(
                report,
                (
                    'compile_error_line_ratio',
                    'compile.error_line_ratio',
                    'metrics.compile_error_line_ratio',
                    'summary.compile_error_line_ratio',
                ),
            )
            s0['loc'] = metric(loc, s0['report'], loc_field)
            s0['compile_error_line_ratio'] = metric(ratio, s0['report'], ratio_field)

    s1: Dict[str, Any] = {
        'status': 'missing',
        'report': None,
        'summary': None,
    }
    if s1_path:
        report, error = load_json(s1_path)
        if report is None:
            s1['status'] = 'invalid'
            s1['error'] = error
        else:
            s1['status'] = 'present'
            s1['report'] = relative(s1_path)
            s1['summary'] = report.get('summary')

    return {
        'id': library_id,
        'approval_id': approval_id,
        'authorization': approval_id if approval_id else 'PENDING',
        'sensitivity': str(policy.get('sensitivity') or 'unknown'),
        's0': s0,
        's1': s1,
    }


def build(compliance_path: Path, s0_root: Path, s1_root: Path, only: Sequence[str]) -> Dict[str, Any]:
    compliance, error = load_json(compliance_path)
    if compliance is None:
        raise SystemExit(f'cannot read compliance config: {error}')
    policies = compliance.get('approved_libraries') or ()
    selected = [item for item in policies if not only or str(item.get('id')) in only]
    entries = [library_entry(item, s0_root, s1_root) for item in selected]
    return {
        'schema_version': 1,
        'generated_at': datetime.now().isoformat(timespec='seconds'),
        'formal_acceptance': False,
        'compliance': relative(compliance_path),
        'libraries': entries,
    }


def markdown(payload: Dict[str, Any]) -> str:
    lines = [
        '# XDtranC 五库验收总表',
        '',
        f"- 生成时间：{payload['generated_at']}",
        f"- 合规配置：`{payload['compliance']}`",
        "- `formal_acceptance`: **false**",
        '',
        '| 库 | LOC | S0 编译错误行占比 | S1 passed / failed / missing / blocked | 授权 | S0 来源 | S1 来源 |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ]
    for entry in payload['libraries']:
        loc = entry['s0']['loc']['value']
        ratio = entry['s0']['compile_error_line_ratio']['value']
        summary = entry['s1']['summary'] or {}
        counts = ' / '.join(str(summary.get(key, 'missing')) for key in ('passed', 'failed', 'missing', 'blocked'))
        lines.append(
            '| {id} | {loc} | {ratio} | {counts} | {auth} | {s0} | {s1} |'.format(
                id=entry['id'],
                loc='missing' if loc is None else loc,
                ratio='missing' if ratio is None else ratio,
                counts=counts,
                auth=entry['authorization'],
                s0=entry['s0']['report'] or 'missing',
                s1=entry['s1']['report'] or 'missing',
            )
        )
    lines += [
        '',
        '缺失的产物写 `missing` / `null`，不写 0；`formal_acceptance` 永远为 `false`。',
        '',
        '## 复算',
        '',
        '```powershell',
        'python scripts/report/build_report.py --out outputs/acceptance',
        '```',
        '',
        '- `summary.json` 中每个指标带 `source`（产物相对路径）与 `field`（字段名）。',
        '- S0 输入：`outputs/real-convert/**/report.json`。',
        '- S1 输入：`outputs/validation/**/validation-report.json`。',
        '- 授权：`desktop/config/compliance.json` 的 `approval_id`。',
        '',
        '## 口径',
        '',
        '- 四态：`passed`/`failed` 计入失败率分母；`missing`/`blocked` 不计。',
        '- `test_failure_rate = failed / (passed + failed)`，分母为 0 时为 `null`。',
        '- 未运行、缺产物、缺工具只能记 `missing` / `blocked`。',
    ]
    return '\n'.join(lines) + '\n'


def main() -> int:
    parser = argparse.ArgumentParser(description='Build the five-library acceptance summary')
    parser.add_argument('--compliance', default=str(DEFAULT_COMPLIANCE))
    parser.add_argument('--s0-root', default=str(DEFAULT_S0_ROOT))
    parser.add_argument('--s1-root', default=str(DEFAULT_S1_ROOT))
    parser.add_argument('--out', default=str(REPO_ROOT / 'outputs' / 'acceptance'))
    parser.add_argument('--docs', default=str(REPO_ROOT / 'docs' / 'acceptance-report.md'))
    parser.add_argument('--only', default='', help='comma-separated library ids')
    args = parser.parse_args()

    only = [item.strip() for item in args.only.split(',') if item.strip()]
    payload = build(
        Path(args.compliance),
        Path(args.s0_root),
        Path(args.s1_root),
        only,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path = out_dir / 'summary.json'
    summary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    docs_path = Path(args.docs)
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text(markdown(payload), encoding='utf-8')
    print(json.dumps({'summary': str(summary_path), 'docs': str(docs_path)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
