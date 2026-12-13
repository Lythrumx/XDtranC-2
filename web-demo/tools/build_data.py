# -*- coding: utf-8 -*-
"""把 XDtranC 缓存样本导出为网页版只读回放数据集（data.js + samples.json）。

只读：不调用模型、不编译。数据全部来自已有产物目录。
测试口径校正：旧缓存 report.tests.status 可能是 'passed'，但 stdout 显示 TOTAL: 0
（等于没跑）。本脚本按 stdout 重新判定，并保留原始字段以便对照。
"""
import datetime
import json
import os
import re

SESSION_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC_DIR = os.path.join(SESSION_ROOT, 'outputs', 'real-convert')
OUT_DIR = os.path.join(SESSION_ROOT, 'web-demo', 'data')

TODO_MARKER = 'throw Exception("TODO")'
ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[a-zA-Z]')
TOTAL_RE = re.compile(r'TOTAL[:=]\s*(\d+)')
FAILED_RE = re.compile(r'FAILED[:=]\s*(\d+)')

SAMPLES = [
    dict(id='cart-split-demo3', dir='cart-split-demo3', kind='primary',
         title='cart.cpp · 类拆分样例',
         blurb='类骨架与 extend 成员拆成 4 块；编译通过；测试 15/15 真实通过。'),
    dict(id='inventory-contract2', dir='inventory-contract2', kind='contract',
         title='inventory.cpp · 符号契约样例',
         blurb='500 行 → 507 行；2 块；编译通过；测试未运行；2 条 unsupported。'),
    dict(id='cart-contract2', dir='cart-contract2', kind='contract',
         title='cart.cpp · 单块样例',
         blurb='206 行 → 244 行；1 块；编译通过；测试未运行。'),
    dict(id='inventory-repair-demo', dir='inventory-repair-demo', kind='repair',
         title='inventory.cpp · 修复闭环',
         blurb='500 → 487 行；2 块；编译通过；一轮修复改动 0.58% 消除 2 个 import 错误；测试未运行（TOTAL: 0）。'),
    dict(id='tinyxml2-fill3-20261212', dir='tinyxml2-fill3-20261212', kind='boundary',
         title='tinyxml2 · 真实大库填充',
         blurb='60 块填充完成（59/59，签名漂移 0）；编译失败 126 错：C 指针 / FFI 语义差异；含超预算 main 占位。'),
]


EXTERNALS_SAMPLE = 12
SIG_MAX = 160


def trim_sym(sym):
    if not isinstance(sym, dict):
        return sym
    out = {}
    for k in ('name', 'qualified', 'kind', 'chunk', 'fragment', 'owner', 'start', 'end'):
        if sym.get(k) is not None:
            out[k] = sym[k]
    sig = sym.get('signature')
    if sig:
        sig = str(sig)[:SIG_MAX]
        out['signature'] = sig
    return out


def trim_contract(con):
    """本块 defines 保留完整；externals 只留采样与总数，避免重复堆体积。"""
    con = con or {}
    defines = [trim_sym(x) for x in (con.get('defines') or [])]
    externals = [trim_sym(x) for x in (con.get('externals') or [])]
    return dict(
        entry=con.get('entry'),
        defines=defines,
        defines_total=len(defines),
        externals=externals[:EXTERNALS_SAMPLE],
        externals_total=len(externals),
    )


def trim_units(units):
    return [trim_sym(u) for u in (units or [])]


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def clean(text):
    if not text:
        return ''
    return ANSI_RE.sub('', text)


def judge_tests(report_tests):
    """按 stdout 重新判定测试状态；报告字段单独保留。"""
    shipped = (report_tests or {}).get('status')
    stdout = clean((report_tests or {}).get('stdout') or '')
    total_m = TOTAL_RE.search(stdout)
    failed_m = FAILED_RE.search(stdout)
    total = int(total_m.group(1)) if total_m else None
    failed = int(failed_m.group(1)) if failed_m else None
    if total is None:
        display = 'unknown'
        reason = '未在 stdout 中找到 TOTAL 计数'
    elif total == 0:
        display = 'no_tests_executed'
        reason = 'TOTAL: 0，未执行任何用例（等同于未运行）'
    elif failed:
        display = 'failed'
        reason = f'TOTAL: {total}，FAILED: {failed}'
    else:
        display = 'passed'
        reason = f'TOTAL: {total}，FAILED: 0，逐用例真实通过'
    return dict(shipped=shipped, display=display, reason=reason,
                total=total, failed=failed, stdout=stdout)


def read_chunk_target(sample_dir, cid):
    name = 'chunk_%04d.cj' % cid
    path = os.path.join(sample_dir, 'target', 'src', name)
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return name, f.read()
    return name, ''


def read_text(path):
    if not path or not os.path.exists(path) or os.path.isdir(path):
        return ''
    with open(path, encoding='utf-8') as f:
        return f.read()


def build_repair(d):
    """提取 repair-1 的补丁、修复前后文本与修复后诊断。"""
    r1 = os.path.join(d, 'repair-1')
    if not os.path.isdir(r1):
        return None
    patch = load_json(os.path.join(r1, 'patch.json')) or {}
    diag_after = load_json(os.path.join(r1, 'diagnostics-after.json')) or []
    if isinstance(diag_after, dict):
        diag_after = diag_after.get('diagnostics') or []
    files = []
    bdir = os.path.join(r1, 'before', 'src')
    adir = os.path.join(r1, 'after', 'src')
    if os.path.isdir(bdir):
        for name in sorted(os.listdir(bdir)):
            files.append(dict(
                name=name,
                before=read_text(os.path.join(bdir, name)),
                after=read_text(os.path.join(adir, name)),
            ))
    return dict(patch=patch, diagnostics_after=diag_after, files=files)


def build_sample(spec):
    d = os.path.join(SRC_DIR, spec['dir'])
    plan = load_json(os.path.join(d, 'plan.json')) or {}
    report = load_json(os.path.join(d, 'report.json')) or {}
    src_map = load_json(os.path.join(d, 'source-map.json'))

    chunks = []
    for ch in (plan.get('chunks') or []):
        cid = ch.get('id')
        cj_name, cj_text = read_chunk_target(d, cid)
        chunks.append(dict(
            id=cid,
            path=ch.get('path'),
            start=ch.get('start'),
            end=ch.get('end'),
            cpp_text=ch.get('text') or '',
            cangjie_name=cj_name,
            cangjie_text=cj_text,
            cangjie_lines=(cj_text.count('\n') + 1) if cj_text else 0,
            contract=trim_contract(ch.get('contract')),
            units=trim_units(ch.get('units')),
            ffi=ch.get('ffi') or [],
            has_todo_placeholder=TODO_MARKER in cj_text,
        ))

    tests = judge_tests(report.get('tests'))
    compile_info = report.get('compile') or {}
    notes = []
    if tests['shipped'] != tests['display']:
        notes.append('报告字段为 tests.status=%s，但 stdout 判定为 %s：%s。'
                     % (tests['shipped'], tests['display'], tests['reason']))
    if (report.get('unsupported') or []):
        notes.append('含 %d 条 unsupported：已主动标注的语义/ABI 边界。' % len(report['unsupported']))
    if any(c['has_todo_placeholder'] for c in chunks):
        notes.append('存在未填充的骨架占位（throw TODO），属超预算片段，未调用模型。')

    return dict(
        id=spec['id'],
        kind=spec['kind'],
        title=spec['title'],
        blurb=spec['blurb'],
        status=report.get('status'),
        formal_acceptance=report.get('formal_acceptance'),
        source=dict(
            path=((plan.get('files') or [{}])[0].get('path')),
            lines=report.get('source_lines'),
            bytes=((plan.get('files') or [{}])[0].get('bytes')),
            sha256=((plan.get('files') or [{}])[0].get('sha256')),
            includes=((plan.get('files') or [{}])[0].get('includes') or []),
            symbols=((plan.get('files') or [{}])[0].get('symbols') or []),
            files=plan.get('files') or [],
        ),
        metrics=dict(
            chunk_count=report.get('chunk_count'),
            source_lines=report.get('source_lines'),
            target_lines=report.get('target_lines'),
            compile_status=compile_info.get('status'),
            compile_returncode=compile_info.get('returncode'),
            test_display=tests['display'],
            test_total=tests['total'],
            test_failed=tests['failed'],
            unsupported_n=len(report.get('unsupported') or []),
            test_failure_rate=report.get('test_failure_rate'),
            compile_error_line_ratio=report.get('compile_error_line_ratio'),
        ),
        tests=tests,
        compile_log=dict(status=compile_info.get('status'),
                         returncode=compile_info.get('returncode'),
                         stdout=clean(compile_info.get('stdout')),
                         stderr=clean(compile_info.get('stderr'))),
        limitations=report.get('limitations') or [],
        unsupported=report.get('unsupported') or [],
        notes=notes,
        source_map=src_map,
        repair=build_repair(d),
        chunks=chunks,
    )


def main():
    data = dict(
        generated_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        generator='web-demo/tools/build_data.py',
        readonly=True,
        policy=dict(
            read_only='只读回放：不调用模型、不编译、不提交任务',
            formal_acceptance=False,
            test_rule='TOTAL: 0 视为未运行（no_tests_executed），不沿用旧报告的 passed 字段',
        ),
        samples=[build_sample(s) for s in SAMPLES],
    )
    os.makedirs(OUT_DIR, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT_DIR, 'samples.json'), 'w', encoding='utf-8') as f:
        f.write(payload)
    with open(os.path.join(OUT_DIR, 'data.js'), 'w', encoding='utf-8') as f:
        f.write('window.XDTRAN_C_DATA = ' + payload.replace('</', '<\\/') + ';\n')

    total_chunks = sum(len(s['chunks']) for s in data['samples'])
    print('samples=%d chunks=%d' % (len(data['samples']), total_chunks))
    for s in data['samples']:
        print('  %-24s chunks=%-3s cpp_lines=%-5s cj_lines=%-5s compile=%-7s tests=%s' % (
            s['id'], s['metrics']['chunk_count'], s['metrics']['source_lines'],
            s['metrics']['target_lines'], s['metrics']['compile_status'],
            s['metrics']['test_display']))


if __name__ == '__main__':
    main()
