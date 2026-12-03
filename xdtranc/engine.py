"""XDtranC: dependency-free, local C++ migration prototype."""
import argparse, difflib, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

EXTENSIONS = {'.cpp', '.cc', '.cxx', '.h', '.hpp', '.hxx'}
IGNORE = {'.git', 'node_modules', 'build', '.deepworks', '__pycache__'}

def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def _strip_code(line, in_block):
    """Remove comments and string literals while preserving braces/semicolons outside them."""
    out, i, n = [], 0, len(line)
    while i < n:
        if in_block:
            j = line.find('*/', i)
            if j < 0: return ''.join(out), True
            in_block = False; i = j + 2; continue
        if line.startswith('//', i): break
        if line.startswith('/*', i): in_block = True; i += 2; continue
        ch = line[i]
        if ch in '"\'':
            quote = ch; out.append(' '); i += 1
            while i < n:
                if line[i] == '\\': i += 2
                elif line[i] == quote: i += 1; break
                else: i += 1
            continue
        out.append(ch); i += 1
    return ''.join(out), in_block

def _clean(text):
    out, block = [], False
    for line in text.splitlines(keepends=True):
        code, block = _strip_code(line, block)
        out.append(code)
    return ''.join(out)

def _unit_meta(text):
    clean = _clean(text)
    lines = [l.strip() for l in clean.splitlines() if l.strip()]
    head = lines[0] if lines else ''
    if head.startswith('template'):
        head = re.sub(r'^template\s*<.*?>\s*', '', head) or (lines[1] if len(lines) > 1 else '')
    name, kind = None, 'declaration'
    m = re.search(r'\b(class|struct|enum|union|namespace)\s+(\w+)', head)
    if m: kind, name = m.group(1), m.group(2)
    else:
        m = re.match(r'using\s+(\w+)\s*=', head)
        if m: kind, name = 'alias', m.group(1)
        else:
            m = re.search(r'([A-Za-z_]\w*)\s*\(', head)
            if m: kind, name = 'function', m.group(1)
            else:
                m = re.search(r'([A-Za-z_]\w*)\s*(?:=|;)', head)
                if m: kind, name = 'variable', m.group(1)
    signature = head[:200]
    return {'name': name or 'anonymous', 'kind': kind, 'signature': signature}

def _top_level_units(text):
    """Split into top-level C++ declarations; never end a unit inside braces."""
    lines = text.splitlines(keepends=True)
    units, header, start, depth, block = [], [], 1, 0, False
    for number, line in enumerate(lines, 1):
        code, block = _strip_code(line, block)
        stripped = code.strip()
        for ch in code:
            if ch == '{': depth += 1
            elif ch == '}': depth = max(0, depth - 1)
        ended = depth == 0 and bool(stripped) and (stripped.startswith('#') or stripped.endswith(';') or stripped.endswith('}'))
        if ended:
            item = {'start': start, 'end': number, 'text': ''.join(lines[start-1:number])}
            (header if stripped.startswith('#') else units).append(item)
            start = number + 1
    if start <= len(lines):
        tail = ''.join(lines[start-1:])
        if tail.strip(): units.append({'start': start, 'end': len(lines), 'text': tail, 'incomplete': True})
    return units, header

def _add_chunks(rel, text, budget, chunks, warnings):
    units, _ = _top_level_units(text)
    if not units:
        warnings.append(f'{rel}: 未发现顶层声明'); return
    current, size = [], 0
    def emit():
        nonlocal current, size
        if not current: return
        start, end = current[0]['start'], current[-1]['end']
        chunk = {'id': len(chunks)+1, 'path': rel, 'start': start, 'end': end,
                 'text': ''.join(u['text'] for u in current),
                 'units': [dict(u['meta'], start=u['start'], end=u['end']) for u in current]}
        if size > budget:
            chunk['oversize'] = True
            warnings.append(f'{rel}:{start}-{end} 顶层声明超过片段预算，未拆分')
        if any(u['meta']['name'] == 'main' for u in current): chunk['entry'] = True
        chunks.append(chunk); current, size = [], 0
    for unit in units:
        unit['meta'] = _unit_meta(unit['text'])
        if unit.get('incomplete'):
            warnings.append(f'{rel}:{unit["start"]}-{unit["end"]} 文件结尾声明不完整')
        if current and size + len(unit['text']) > budget:
            emit()
        current.append(unit); size += len(unit['text'])
    emit()

def _attach_contracts(chunks):
    symbols = [{'name': u['name'], 'kind': u['kind'], 'chunk': c['id'], 'signature': u['signature']}
               for c in chunks for u in c['units']]
    for chunk in chunks:
        own = {u['name'] for u in chunk['units']}
        seen, externals = set(), []
        for item in symbols:
            if item['name'] in own or item['name'] in seen: continue
            seen.add(item['name']); externals.append(item)
        chunk['contract'] = {
            'defines': [{'name': u['name'], 'kind': u['kind'], 'signature': u['signature']} for u in chunk['units']],
            'externals': externals,
            'entry': bool(chunk.get('entry')),
        }

def inspect_project(root, budget=12000):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or budget < 1000:
        raise ValueError('需要项目目录，片段字符预算至少 1000')
    files, chunks, warnings = [], [], []
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE and not (Path(base)/d).is_symlink())
        for name in sorted(names):
            p = Path(base)/name
            if p.is_symlink():
                warnings.append(f'跳过符号链接：{p.relative_to(root)}'); continue
            rel = p.relative_to(root).as_posix()
            if p.stat().st_size > 2_000_000:
                warnings.append(f'文件过大未读取：{rel}'); continue
            raw = p.read_bytes()
            record = {'path': rel, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'kind': 'resource'}
            if p.suffix.lower() in EXTENSIONS:
                try:
                    text = raw.decode('utf-8-sig')
                except UnicodeDecodeError:
                    record['kind'] = 'unsupported_encoding'; files.append(record); continue
                lines = text.splitlines(keepends=True)
                record.update(kind='source', lines=len(lines), includes=re.findall(r'^\s*#\s*include\s*[<"]([^>"]+)', text, re.M), symbols=re.findall(r'\b(?:class|struct|enum)\s+(\w+)', text))
                for number, line in enumerate(lines, 1):
                    if len(line) > budget:
                        raise ValueError(f'{rel}:{number} 单行超预算，需要人工切分')
                _add_chunks(rel, text, budget, chunks, warnings)
            files.append(record)
    if not chunks:
        raise ValueError('未找到 UTF-8 C++ 源文件')
    _attach_contracts(chunks)
    return {'root': str(root), 'analysis': 'heuristic-not-clang', 'source_lines': sum(f.get('lines',0) for f in files), 'files': files, 'chunks': chunks, 'warnings': warnings, 'limitations': ['包含依赖与类型名为正则启发式提取，不提供完整调用图或宏语义', '按顶层声明边界切分并生成符号契约；单条声明超过预算时不拆分并标记', '非精确 tokenizer 预算；资源仅清点，不自动迁移；尚不支持正式验收']}

def provider(config, messages, schema='code'):
    if not config.get('approve_source_upload'):
        raise ValueError('未批准源码发送到模型服务')
    url = config.get('endpoint','')
    if not url.startswith('https://'):
        raise ValueError('模型 endpoint 必须使用 HTTPS')
    key = os.environ.get(config.get('api_key_env','XDTRANC_API_KEY'))
    if not key:
        raise ValueError('缺少模型 API Key 环境变量')
    body = json.dumps({'model': config['model'], 'messages': messages, 'temperature': 0, 'max_tokens': config.get('max_output_tokens',4096)}).encode()
    req = urllib.request.Request(url, data=body, headers={'Content-Type':'application/json', 'Authorization':'Bearer '+key})
    # Do not follow redirects carrying source or credentials.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs): return None
    with urllib.request.build_opener(NoRedirect).open(req, timeout=120) as response:
        data = json.loads(response.read(4_000_001))
    text = data['choices'][0]['message']['content'].strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    result = json.loads(text)
    if not isinstance(result, dict) or not isinstance(result.get('unsupported'), list):
        raise ValueError('模型响应须包含 unsupported 数组')
    if schema == 'code':
        if not isinstance(result.get('code'), str):
            raise ValueError('模型响应须包含 code 字符串')
        if len(result['code']) > 500_000:
            raise ValueError('模型响应过大')
    elif schema == 'files':
        files = result.get('files')
        if not isinstance(files, dict) or not files or len(files) > 50:
            raise ValueError('修复响应须包含 1-50 个文件的 files 对象')
        for name, content in files.items():
            if not isinstance(name, str) or not isinstance(content, str) or len(content) > 500_000:
                raise ValueError('修复响应中的文件格式非法')
    else:
        raise ValueError('未知响应 schema')
    return result

def _requires_ascii_workaround(path):
    """cjc/cjpm 1.0.6 on Windows cannot handle non-ASCII paths (Invalid unicode scalar value)."""
    return os.name == 'nt' and not str(Path(path).resolve()).isascii()

def _ascii_work_root():
    for candidate in (Path(tempfile.gettempdir()), Path(os.environ.get('PUBLIC', r'C:\Users\Public'))):
        try:
            if not candidate.is_dir() or not str(candidate).isascii():
                continue
            probe = tempfile.mkdtemp(prefix='xdtranc-probe-', dir=str(candidate))
            os.rmdir(probe)
            return candidate
        except OSError:
            continue
    raise OSError('没有可写的 ASCII 临时目录；请将 TEMP 指向 ASCII 路径')

def command(argv, cwd, approved):
    if not approved:
        return {'status':'blocked', 'reason':'构建或测试命令未批准'}
    if not isinstance(argv, list) or not argv or any(not isinstance(a,str) for a in argv):
        return {'status':'blocked', 'reason':'命令必须是非空 argv 字符串数组'}
    work = None
    try:
        exec_dir = Path(cwd)
        if _requires_ascii_workaround(exec_dir):
            work = Path(tempfile.mkdtemp(prefix='xdtranc-build-', dir=str(_ascii_work_root())))
            shutil.copytree(exec_dir, work, dirs_exist_ok=True, ignore=shutil.ignore_patterns('target', '.cjpm', '__pycache__'))
            exec_dir = work
        p = subprocess.run(argv, cwd=exec_dir, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120, shell=False)
        result = {'status':'passed' if p.returncode == 0 else 'failed', 'returncode':p.returncode, 'stdout':p.stdout[-100000:], 'stderr':p.stderr[-100000:]}
        if work is not None:
            # Keep diagnostics pointing at the user-visible project instead of the temp build dir.
            result['ascii_workdir'] = True
            result['stdout'] = result['stdout'].replace(str(work), str(cwd))
            result['stderr'] = result['stderr'].replace(str(work), str(cwd))
        return result
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'status':'blocked', 'reason':type(exc).__name__}
    finally:
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)

ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')

def _strip_ansi(text):
    return ANSI_RE.sub('', text or '')

def _diagnostic_category(message):
    m = (message or '').lower()
    if "'main' is missing" in m: return 'missing_entry'
    if 'is not a member of' in m: return 'unknown_member'
    if 'not accessible in package' in m or 'cannot import' in m: return 'import'
    if 'undeclared' in m or 'unknown identifier' in m or 'cannot find' in m: return 'undefined'
    if 'syntax' in m or 'unexpected' in m: return 'syntax'
    if 'type mismatch' in m or ('expected' in m and 'got' in m): return 'type_mismatch'
    if m.startswith('expected') or 'expected token' in m: return 'syntax'
    return 'other'

def _diagnostic_context(target, diag):
    root = Path(target).resolve()
    if not diag.get('file') or not diag.get('line'): return None
    p = (root / diag['file']).resolve()
    if root != p and root not in p.parents: return None
    try: lines = p.read_text(encoding='utf-8').splitlines()
    except OSError: return None
    start, end = max(1, diag['line'] - 2), min(len(lines), diag['line'] + 2)
    return '\n'.join(f'{i}: {lines[i-1]}' for i in range(start, end + 1))[:600]

def parse_diagnostics(result, target=None):
    text = _strip_ansi((result or {}).get('stderr', '')) + '\n' + _strip_ansi((result or {}).get('stdout', ''))
    found, pending = [], None
    loc_re = re.compile(r'==>\s*(.+?):(\d+):(\d+):\s*$')
    sev_re = re.compile(r'^(error|warning)(?:\[[^\]]+\])?:\s*(.*)$')
    for raw in text.splitlines():
        line = raw.strip()
        m = loc_re.search(line)
        if m and pending is not None:
            pending['file'], pending['line'], pending['column'] = m.group(1).strip(), int(m.group(2)), int(m.group(3))
            found.append(pending); pending = None; continue
        m = sev_re.match(line)
        if m:
            if pending is not None: found.append(pending)
            pending = {'severity': m.group(1), 'message': m.group(2).strip(), 'file': None, 'line': None, 'column': None}
    if pending is not None: found.append(pending)
    for d in found:
        d['category'] = _diagnostic_category(d['message'])
        if target and d.get('file'):
            try:
                p = Path(d['file'])
                if p.is_absolute():
                    d['file'] = str(p.resolve().relative_to(Path(target).resolve())).replace('\\', '/')
            except (ValueError, OSError):
                d['file'] = None
        d['key'] = f"{d.get('file')}:{d.get('line')}:{d.get('column')}:{d['message']}"
    unique, seen = [], set()
    for d in found:
        if d['key'] in seen: continue
        seen.add(d['key']); unique.append(d)
    if target:
        for d in unique: d['context'] = _diagnostic_context(target, d)
    return unique

def _summarize_diagnostics(diagnostics):
    by = {}
    for d in diagnostics:
        if d.get('severity') == 'error': by[d['category']] = by.get(d['category'], 0) + 1
    return {'errors': sum(1 for d in diagnostics if d.get('severity') == 'error'),
            'warnings': sum(1 for d in diagnostics if d.get('severity') == 'warning'), 'by_category': by}

def _target_lines(target):
    return sum(len(p.read_text(encoding='utf-8').splitlines()) for p in (Path(target)/'src').glob('*.cj'))

def _error_line_ratio(diagnostics, target_lines):
    lines = {d['line'] for d in diagnostics if d.get('severity') == 'error' and d.get('line')}
    return round(len(lines) / target_lines, 4) if target_lines else None

def _allowed_files(target):
    return {p.relative_to(Path(target)).as_posix() for p in (Path(target)/'src').glob('*.cj')}

def _validate_patch(result, target):
    files = result.get('files')
    if not isinstance(files, dict) or not files: raise ValueError('修复响应没有 files')
    allowed, out = _allowed_files(target), {}
    for raw, content in files.items():
        if not isinstance(raw, str) or not isinstance(content, str): raise ValueError('文件补丁格式非法')
        name = raw.replace('\\', '/')
        if name.startswith('/') or name.startswith('../') or '/../' in name or ':' in name:
            raise ValueError(f'拒绝越界路径：{raw}')
        if name not in allowed: raise ValueError(f'拒绝未知文件：{raw}')
        if len(content) > 500_000: raise ValueError('补丁文件过大')
        out[name] = content
    return out

def _change_stats(old, new):
    old_lines, new_lines = old.splitlines(), new.splitlines()
    ratio = difflib.SequenceMatcher(None, old_lines, new_lines).ratio()
    changed = round(1 - ratio, 4)
    return changed, changed > 0.3

def _next_repair_round(output):
    i = 1
    while (Path(output)/f'repair-{i}').exists(): i += 1
    return i

def _repair_round(output, target, diagnostics, config, approved):
    errors = [d for d in diagnostics if d.get('severity') == 'error']
    allowed = _allowed_files(target)
    sources = {n: (Path(target)/n).read_text(encoding='utf-8') for n in sorted(allowed)}
    if sum(len(v) for v in sources.values()) > 60000:
        return {'status':'blocked', 'reason':'自动修复上下文超过 60000 字符，转人工'}
    round_no = _next_repair_round(output)
    repair_dir = Path(output)/f'repair-{round_no}'
    prompt = ('修复仓颉编译错误。只返回 JSON {"files":{"src/chunk_0001.cj":"完整替换文件"},"unsupported":[]}。\n'
              '只修改必要文件，不要新增文件，不要修改 cjpm.toml，不要改变业务语义。\n'
              '诊断（已去重）：' + json.dumps([{k:d.get(k) for k in ('file','line','column','category','message','context')} for d in errors][:20], ensure_ascii=False) + '\n'
              '当前源码：' + json.dumps(sources, ensure_ascii=False))
    try:
        result = provider(config, [{'role':'user','content':prompt}], schema='files')
        files = _validate_patch(result, target)
    except Exception as exc:
        return {'status':'rejected', 'reason':type(exc).__name__+': '+str(exc)[:300],
                'history':{'round':round_no, 'status':'rejected', 'reason':str(exc)[:300]}}
    changes, major = [], False
    for name, content in files.items():
        old = sources.get(name, '')
        changed, is_major = _change_stats(old, content)
        major = major or is_major
        changes.append({'path':name, 'changed_ratio':changed, 'major':is_major,
                        'before_sha':hashlib.sha256(old.encode()).hexdigest()[:16],
                        'after_sha':hashlib.sha256(content.encode()).hexdigest()[:16]})
    if all(c['changed_ratio'] == 0 for c in changes):
        return {'status':'no_change', 'reason':'模型未修改文件', 'history':{'round':round_no, 'status':'no_change', 'files':changes}}
    if major and not config.get('approve_repairs'):
        for name, content in files.items():
            p = repair_dir/'proposed'/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding='utf-8')
        dump(repair_dir/'patch.json', {'round':round_no, 'status':'awaiting_approval', 'major':True, 'files':changes, 'diagnostics_before':errors[:20]})
        return {'status':'awaiting_approval', 'reason':'重大修改待确认',
                'history':{'round':round_no, 'status':'awaiting_approval', 'files':changes, 'major':True}}
    (repair_dir/'before').mkdir(parents=True); (repair_dir/'after').mkdir(parents=True)
    for name, content in files.items():
        old = sources.get(name, '')
        for sub, data in (('before', old), ('after', content)):
            p = repair_dir/sub/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(data, encoding='utf-8')
        (Path(target)/name).write_text(content, encoding='utf-8')
    shutil.copytree(target, repair_dir/'snapshot', ignore=shutil.ignore_patterns('target','.cjpm','__pycache__'))
    dump(repair_dir/'patch.json', {'round':round_no, 'status':'applied', 'major':major,
                                   'approved_by':('config' if config.get('approve_repairs') else 'auto') if major else 'auto',
                                   'files':changes, 'diagnostics_before':errors[:20]})
    compile_result = command(config.get('compile_argv'), target, approved)
    dump(Path(output)/f'compile-repair-{round_no}.json', compile_result)
    after = parse_diagnostics(compile_result, target)
    dump(repair_dir/'diagnostics-after.json', after[:50])
    history = {'round':round_no, 'status':'applied', 'files':changes, 'major':major,
               'approved_by':('config' if config.get('approve_repairs') else 'auto') if major else 'auto',
               'compile_status':compile_result['status'],
               'error_count_before':len(errors),
               'error_count_after':sum(1 for d in after if d.get('severity') == 'error')}
    return {'status':'applied', 'compile':compile_result, 'diagnostics':after, 'history':history}

def _run_repairs(output, target, report, config, approved, diagnostics):
    report.setdefault('repairs', [])
    max_rounds = min(3, max(0, int(config.get('repair_rounds', 3))))
    for _ in range(max_rounds):
        if report['compile']['status'] != 'failed': break
        errors = [d for d in diagnostics if d.get('severity') == 'error']
        if not errors: break
        outcome = _repair_round(output, target, diagnostics, config, approved)
        if outcome.get('history'): report['repairs'].append(outcome['history'])
        if outcome['status'] != 'applied':
            report['limitations'].append(f"修复轮次 {outcome.get('history',{}).get('round','?')}：{outcome.get('reason') or outcome['status']}")
            if outcome['status'] == 'awaiting_approval':
                report['reason'] = '存在重大修改待人工确认，建议已保存到 repair-*/proposed'
            break
        report['compile'] = outcome['compile']
        diagnostics = outcome['diagnostics']
        report['diagnostics'] = _summarize_diagnostics(diagnostics)
        report['compile_error_line_ratio'] = _error_line_ratio(diagnostics, _target_lines(target))
        report.setdefault('snapshots', []).append(f"repair-{outcome['history']['round']}")
    report['remaining_diagnostics'] = [{k:d.get(k) for k in ('file','line','column','severity','category','message')}
                                       for d in diagnostics if d.get('severity') == 'error'][:100]
    return report

def run(root, output, config=None, mode='analyze', budget=12000,
        frontend='heuristic', compile_commands=None, clang=None):
    config = config or {}
    root, output = Path(root).resolve(), Path(output).resolve()
    if output == root or output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError('输入与输出目录必须相互独立，不能嵌套')
    if output.exists():
        raise ValueError('输出目录已存在；请使用新的运行目录，保留历史记录')
    plan = inspect_project(root,budget)
    output.mkdir(parents=True)
    if frontend != 'heuristic':
        try:
            try:
                from xdtranc import frontend as frontend_module
            except ImportError:
                sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
                from xdtranc import frontend as frontend_module
            model = frontend_module.analyze_project(
                root, compile_commands=compile_commands, clang=clang,
                fallback='error' if frontend == 'clang' else 'heuristic')
            dump(output/'project-model.json', model)
            plan['frontend'] = model['frontend']
            plan['project_model'] = 'project-model.json'
            plan['project_stats'] = model['stats']
            plan['global_symbols'] = [
                {'name': item['qualified_name'], 'kind': item['kind'],
                 'signature': item.get('signature'), 'file': item.get('file')}
                for item in model['symbols']
                if item.get('kind_group') in ('function', 'record')
            ][:300]
        except Exception as exc:
            if frontend == 'clang':
                raise
            plan['frontend'] = {'name': 'heuristic', 'fallback': True,
                                'reason': type(exc).__name__ + ': ' + str(exc)[:300]}
    dump(output/'plan.json', plan)
    report = {'mode':mode, 'status':'analyzed', 'source_lines':plan['source_lines'], 'chunk_count':len(plan['chunks']), 'compile':{'status':'not_run'}, 'tests':{'status':'not_run'}, 'compile_error_line_ratio':None, 'test_failure_rate':None, 'formal_acceptance':False, 'unsupported':[], 'snapshots':[], 'limitations':plan['limitations'], 'frontend':plan.get('frontend'), 'project_model':plan.get('project_model')}
    dump(output/'report.json',report)
    if mode == 'analyze': return report
    if mode != 'convert': raise ValueError('未知模式')
    if len(plan['chunks']) > int(config.get('max_chunks',100)):
        raise ValueError('项目片段数量超过配置预算')
    target = output/'target'; target.mkdir()
    (target/'src').mkdir()
    (target/'cjpm.toml').write_text('[package]\n  cjc-version = "1.0.0"\n  name = "migration"\n  description = "XDtranC generated project"\n  version = "0.1.0"\n  output-type = "executable"\n  src-dir = "src"\n',encoding='utf-8')
    report['limitations'].append('CJPM 配置为模板，需按实际 SDK 校验；多片段组合及测试迁移仍可能需要人工处理')
    contracts = [{'path':f['path'],'symbols':f.get('symbols',[]),'includes':f.get('includes',[])} for f in plan['files'] if f['kind']=='source']
    if plan.get('global_symbols'):
        contracts.append({'project_symbols': plan['global_symbols']})
    context = json.dumps(contracts,ensure_ascii=False)
    if len(context)>20000:
        report.update(status='blocked',reason='全局依赖上下文超过预算，需要缩小项目范围')
        dump(output/'report.json', report); return report
    source_map=[]
    try:
        for chunk in plan['chunks']:
            contract = chunk.get('contract', {})
            rules = ('本片段必须定义：' + json.dumps(contract.get('defines', []), ensure_ascii=False) + '\n'
                     '其它片段已定义、禁止重复声明：' + json.dumps(contract.get('externals', []), ensure_ascii=False) + '\n'
                     + ('本片段包含 main，必须完整实现 main 与全部测试。' if contract.get('entry') else '本片段不包含 main，禁止生成 main。') + '\n'
                     '跨片段调用必须按签名引用，不要重新声明。\n'
                     '仓颉语法约束：异常使用 error.message（Exception 没有 getMessage）；直接使用全局 println/eprintln，不要从 std.env 导入。')
            prompt = ('将 C++ 片段迁移为仓颉，包名 migration。保持语义，不使用占位实现。只返回 JSON {"code":"...","unsupported":[]}。'
                      '无法迁移时明确列出。输出将作为独立 .cj 文件。\n片段契约：\n' + rules +
                      '\n全局清单：' + context + '\n片段：' + json.dumps(chunk, ensure_ascii=False))
            result = provider(config,[{'role':'user','content':prompt}])
            name = f'src/chunk_{chunk["id"]:04d}.cj'
            (target/name).write_text(result['code'],encoding='utf-8')
            source_map.append({'source':chunk['path'],'start':chunk['start'],'end':chunk['end'],'target':name,'mapping':'chunk-level'})
            report['unsupported'].extend(result['unsupported'])
            dump(output/'source-map.json',source_map)
        report['status']='generated'
        shutil.copytree(target,output/'S0')
        report['snapshots'].append('S0')
        approved = bool(config.get('approve_commands'))
        report['compile'] = command(config.get('compile_argv'), target, approved)
        if report['compile'].get('ascii_workdir'):
            report['limitations'].append('检测到非 ASCII 构建路径，已在 ASCII 临时目录执行；日志路径已回写，target 目录不保留构建产物')
        dump(output/'compile-0.json',report['compile'])
        diagnostics = parse_diagnostics(report['compile'], target)
        report['diagnostics'] = _summarize_diagnostics(diagnostics)
        report['compile_error_line_ratio'] = _error_line_ratio(diagnostics, _target_lines(target))
        _run_repairs(output, target, report, config, approved, diagnostics)
        shutil.copytree(target,output/'S1'); report['snapshots'].append('S1')
        if report['compile']['status']=='passed':
            report['tests']=command(config.get('test_argv'),target,approved)
        awaiting = any(r.get('status')=='awaiting_approval' for r in report.get('repairs', []))
        report['status']='needs_review' if report['compile']['status']=='passed' else ('needs_review' if awaiting else 'blocked')
        report['target_lines']=_target_lines(target)
        report['limitations'].append('命令退出码不是逐用例失败率；未冻结配对测试，不计算正式验收指标')
    except Exception as exc:
        report.update(status='failed',reason=type(exc).__name__+': '+str(exc)[:400])
    dump(output/'report.json',report)
    return report

def repair_output(output, config=None):
    config = config or {}
    output = Path(output).resolve(strict=True)
    target = output/'target'
    if not (target/'src').is_dir():
        raise ValueError('输出目录缺少 target/src')
    report_path = output/'report.json'
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {
        'mode':'repair', 'status':'needs_review', 'compile':{'status':'not_run'}, 'tests':{'status':'not_run'},
        'compile_error_line_ratio':None, 'test_failure_rate':None, 'formal_acceptance':False,
        'unsupported':[], 'snapshots':[], 'limitations':[]}
    report['mode'] = 'repair'
    approved = bool(config.get('approve_commands'))
    report['compile'] = command(config.get('compile_argv'), target, approved)
    dump(output/'compile-repair-0.json', report['compile'])
    diagnostics = parse_diagnostics(report['compile'], target)
    report['diagnostics'] = _summarize_diagnostics(diagnostics)
    report['compile_error_line_ratio'] = _error_line_ratio(diagnostics, _target_lines(target))
    _run_repairs(output, target, report, config, approved, diagnostics)
    if report['compile']['status'] == 'passed':
        report['tests'] = command(config.get('test_argv'), target, approved)
    awaiting = any(r.get('status') == 'awaiting_approval' for r in report.get('repairs', []))
    report['status'] = 'needs_review' if report['compile']['status'] == 'passed' else ('needs_review' if awaiting else 'blocked')
    report['target_lines'] = _target_lines(target)
    report.setdefault('limitations', []).append('repair 模式不重新生成 S0/S1；每轮补丁保存在 repair-<n>/before|after|snapshot')
    dump(report_path, report)
    return report

def restore_snapshot(output, name):
    output = Path(output).resolve(strict=True)
    candidates = [output/name/'src', output/name/'snapshot'/'src']
    src_dir = next((p for p in candidates if p.is_dir()), None)
    if src_dir is None:
        raise ValueError(f'找不到快照源码：{name}')
    target_src = output/'target'/'src'
    if not target_src.is_dir(): raise ValueError('输出目录缺少 target/src')
    for p in target_src.glob('*.cj'): p.unlink()
    count = 0
    for p in src_dir.glob('*.cj'):
        shutil.copy2(p, target_src/p.name); count += 1
    return {'restored': name, 'files': count}

def main():
    p=argparse.ArgumentParser(description='C++ → 仓颉原型')
    p.add_argument('source', nargs='?')
    p.add_argument('output', nargs='?')
    p.add_argument('--mode',choices=['analyze','convert','repair','rollback'],default='analyze')
    p.add_argument('--target')
    p.add_argument('--snapshot',default='S0')
    p.add_argument('--config'); p.add_argument('--budget',type=int,default=12000)
    p.add_argument('--frontend',choices=['auto','clang','heuristic'],default='auto')
    p.add_argument('--compile-commands'); p.add_argument('--clang')
    args=p.parse_args()
    config=json.loads(Path(args.config).read_text(encoding='utf-8-sig')) if args.config else {}
    if args.mode == 'repair':
        if not args.target: p.error('repair 模式需要 --target')
        result=repair_output(args.target,config)
    elif args.mode == 'rollback':
        if not args.target: p.error('rollback 模式需要 --target')
        result=restore_snapshot(args.target,args.snapshot)
    else:
        if not args.source or not args.output: p.error('analyze/convert 模式需要 source 和 output')
        result=run(args.source,args.output,config,args.mode,args.budget,
                   args.frontend,args.compile_commands,args.clang)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result.get('status') in {'blocked','failed'} else 0

if __name__=='__main__': raise SystemExit(main())
