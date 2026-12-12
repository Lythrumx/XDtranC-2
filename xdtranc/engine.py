"""XDtranC: dependency-free, local C++ migration prototype."""
import argparse, difflib, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

try:
    from .c_runtime import detect as detect_c_runtime, summarize as summarize_c_runtime, prompt_block as c_runtime_prompt
except ImportError:
    from c_runtime import detect as detect_c_runtime, summarize as summarize_c_runtime, prompt_block as c_runtime_prompt

EXTENSIONS = {'.cpp', '.cc', '.cxx', '.h', '.hpp', '.hxx'}
IGNORE = {'.git', 'node_modules', 'build', '.deepworks', '__pycache__'}

def ensure_cangjie_on_path():
    """Make the installed Cangjie SDK visible to cjpm subprocesses."""
    if shutil.which('cjpm') and shutil.which('cjc'):
        return
    root = Path(os.environ.get('CANGJIE_HOME') or r'D:\Cangjie\1.0.6\cangjie')
    if not root.is_dir():
        return
    candidates = [
        root / 'bin',
        root / 'tools' / 'bin',
        root / 'runtime' / 'lib' / 'windows_x86_64_cjnative',
        root / 'lib' / 'windows_x86_64_cjnative',
    ]
    prefix = [str(p) for p in candidates if p.is_dir()]
    if not prefix:
        return
    os.environ['CANGJIE_HOME'] = str(root)
    os.environ['PATH'] = ';'.join(prefix + [os.environ.get('PATH', '')])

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
    name, kind, owner = None, 'declaration', None
    m = re.search(r'\b(class|struct|enum|union|namespace)\s+(?:[A-Z_][A-Z0-9_]*\s+)?(\w+)', head)
    if m: kind, name = m.group(1), m.group(2)
    else:
        m = re.match(r'using\s+(\w+)\s*=', head)
        if m: kind, name = 'alias', m.group(1)
        else:
            m = re.search(r'([A-Za-z_]\w*)::(~?[A-Za-z_]\w*)\s*\(', head)
            if m: kind, name, owner = 'function', m.group(2), m.group(1)
            else:
                m = re.search(r'([A-Za-z_]\w*)\s*\(', head)
                if m: kind, name = 'function', m.group(1)
                else:
                    m = re.search(r'([A-Za-z_]\w*)\s*(?:=|;)', head)
                    if m: kind, name = 'variable', m.group(1)
    signature = head[:200]
    return {'name': name or 'anonymous', 'kind': kind, 'signature': signature, 'owner': owner}

def _brace_block_bounds(text):
    """Return the first top-level brace pair as (open_index, close_index)."""
    lines = text.splitlines(keepends=True)
    depth, block, opened = 0, False, None
    for index, line in enumerate(lines):
        code, block = _strip_code(line, block)
        for char in code:
            if char == '{':
                if opened is None:
                    opened = index
                depth += 1
            elif char == '}' and opened is not None:
                depth -= 1
                if depth == 0:
                    return opened, index
    return None


def _looks_like_method(text, class_name=''):
    """Conservative discriminator: only move inline method definitions to extend."""
    clean = _clean(text)
    stripped = ' '.join(clean.split())
    if not stripped or stripped.endswith(';'):
        return False
    if re.search(r'\b(?:using|typedef|friend|static_assert|enum)\b', stripped):
        return False
    if re.search(r'\bclass\b|\bstruct\b|\bunion\b', stripped):
        return False
    # Cangjie extend cannot contain override/virtual members; keep them in the class skeleton.
    if re.search(r'\b(?:virtual|override|final)\b', stripped):
        return False
    if class_name and re.search(r'(?:\b' + re.escape(class_name) + r'\s*\(|~\s*' + re.escape(class_name) + r'\s*\()', stripped):
        return False
    return bool(re.search(r'\w+\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{', stripped)
                or re.search(r'\boperator\s*[^\s(]*\s*\(', stripped))


def _qualify(meta, scope, container=None):
    parts = list(scope)
    if container:
        parts.append(container['name'])
    parts.append(meta['name'])
    meta['qualified'] = '.'.join(parts)
    meta['scope'] = list(scope)
    if container:
        meta['container'] = container
    return meta


def _split_class(text, start, end, scope, budget, warnings):
    """Keep the type skeleton/fields; put inline method bodies into extend units."""
    meta = _unit_meta(text)
    name = meta.get('name') or 'anonymous'
    bounds = _brace_block_bounds(text)
    if not bounds:
        return [{'start': start, 'end': end, 'text': text, 'meta': _qualify(dict(meta), scope)}]
    open_index, close_index = bounds
    lines = text.splitlines(keepends=True)
    header = ''.join(lines[:open_index + 1])
    body = lines[open_index + 1:close_index]
    footer = ''.join(lines[close_index:])
    skeleton_parts, methods = [], []
    current, current_start, depth, block = [], None, 0, False
    member_base = start + open_index + 1
    for index, line in enumerate(body):
        code, block = _strip_code(line, block)
        stripped = code.strip()
        if current_start is None:
            if not stripped:
                skeleton_parts.append(line); continue
            if re.match(r'^(?:public|protected|private)\s*:', stripped):
                skeleton_parts.append(line); continue
            if stripped.startswith('#'):
                skeleton_parts.append(line); continue
            current_start = index
        current.append(line)
        for char in code:
            if char == '{': depth += 1
            elif char == '}': depth = max(0, depth - 1)
        ended = depth == 0 and bool(stripped) and (stripped.endswith(';') or stripped.endswith('}'))
        if not ended:
            continue
        raw = ''.join(current)
        if _looks_like_method(raw, name):
            methods.append({'start': member_base + current_start, 'end': member_base + index,
                            'text': raw, 'meta': _qualify(_unit_meta(raw), scope, {'kind': 'class', 'name': name}),
                            'fragment': 'method'})
        else:
            skeleton_parts.extend(current)
        current, current_start = [], None
    if current:
        skeleton_parts.extend(current)
    if not methods:
        return [{'start': start, 'end': end, 'text': text, 'meta': _qualify(dict(meta), scope)}]
    skeleton_text = header + ''.join(skeleton_parts) + footer
    skeleton_meta = _qualify(dict(meta), scope)
    skeleton_meta['container'] = {'kind': 'class', 'name': name}
    skeleton = {'start': start, 'end': end, 'text': skeleton_text,
                'meta': skeleton_meta,
                'container': {'kind': 'class', 'name': name}, 'fragment': 'skeleton'}
    if len(skeleton_text) > budget:
        warnings.append(f'{name}: 类骨架仍超过片段预算，保留完整骨架')
    return [skeleton] + methods


def _parse_units(lines, base_line, scope, budget, warnings, units):
    """Flatten namespaces and split large class bodies into skeleton/extend units."""
    base_line = int(base_line)
    index, start_index, depth, block = 0, None, 0, False
    while index < len(lines):
        line = lines[index]
        code, block = _strip_code(line, block)
        stripped = code.strip()
        if start_index is None:
            if not stripped:
                index += 1; continue
            if stripped.startswith('#') or re.match(r'using\s+namespace\s+', stripped):
                index += 1; continue
            start_index = index
        for char in code:
            if char == '{': depth += 1
            elif char == '}': depth = max(0, depth - 1)
        ended = depth == 0 and bool(stripped) and (stripped.endswith(';') or stripped.endswith('}'))
        if ended:
            text = ''.join(lines[start_index:index + 1])
            start = base_line + start_index
            end = base_line + index
            clean = _clean(text)
            if re.match(r'(?:class|struct|union)\s+[\w:]+\s*;$', clean.strip()):
                start_index = None
                index += 1
                continue
            head = clean.lstrip()
            meta = _unit_meta(text)
            namespace = re.match(r'(?:inline\s+)?namespace(?:\s+(\w+))?\s*\{', head)
            extern_c = re.match(r'extern\s*\{', head)
            class_match = meta.get('kind') in ('class', 'struct', 'union')
            if namespace or extern_c:
                bounds = _brace_block_bounds(text)
                inner = []
                if bounds:
                    open_index, close_index = bounds
                    inner_lines = lines[start_index + open_index + 1:start_index + close_index]
                    inner_scope = scope + ((namespace.group(1),) if namespace and namespace.group(1) else ())
                    _parse_units(inner_lines, start + open_index + 1, inner_scope, budget, warnings, inner)
                if inner:
                    units.extend(inner)
                elif text.strip():
                    units.append({'start': start, 'end': end, 'text': text,
                                  'meta': _qualify(_unit_meta(text), scope)})
            elif class_match:
                units.extend(_split_class(text, start, end, scope, budget, warnings))
            else:
                meta = _qualify(_unit_meta(text), scope)
                owner = meta.get('owner')
                if owner:
                    meta['container'] = {'kind': 'class', 'name': owner}
                    meta['fragment'] = 'method'
                elif meta.get('kind') in ('class', 'struct', 'union', 'enum', 'interface'):
                    meta['container'] = {'kind': meta['kind'], 'name': meta['name']}
                units.append({'start': start, 'end': end, 'text': text, 'meta': meta,
                              'fragment': meta.get('fragment')})
            start_index = None
        index += 1
    if start_index is not None:
        text = ''.join(lines[start_index:])
        if text.strip():
            meta = _qualify(_unit_meta(text), scope)
            units.append({'start': base_line + start_index, 'end': base_line + len(lines),
                          'text': text, 'meta': meta, 'incomplete': True})


def _is_header_declaration(rel, unit):
    """Prototypes in headers are declarations, not independently translatable units."""
    if not rel.lower().endswith(('.h', '.hpp', '.hxx')):
        return False
    meta = unit.get('meta') or {}
    if meta.get('kind') != 'function':
        return False
    clean = _clean(unit.get('text', '')).strip()
    return bool(clean) and clean.endswith(';') and '{' not in clean and '}' not in clean


def _add_chunks(rel, text, budget, chunks, warnings, containers=None):
    units = []
    _parse_units(text.splitlines(keepends=True), 1, (), budget, warnings, units)
    units = [unit for unit in units if not _is_header_declaration(rel, unit)]
    if not units:
        warnings.append(f'{rel}: 未发现顶层声明'); return
    current, size, group = [], 0, None
    def unit_group(unit):
        meta = unit['meta']
        container = meta.get('container')
        return (tuple(meta.get('scope', [])), (container or {}).get('name'), unit.get('fragment'))
    def emit():
        nonlocal current, size, group
        if not current: return
        start, end = current[0]['start'], current[-1]['end']
        meta = current[0]['meta']
        chunk = {'id': len(chunks)+1, 'path': rel, 'start': start, 'end': end,
                 'text': ''.join(u['text'] for u in current),
                 'units': [dict(u['meta'], start=u['start'], end=u['end']) for u in current]}
        if meta.get('scope'): chunk['scope'] = list(meta['scope'])
        if meta.get('container'): chunk['container'] = dict(meta['container'])
        if current[0].get('fragment'): chunk['fragment'] = current[0]['fragment']
        if size > budget:
            chunk['oversize'] = True
            warnings.append(f'{rel}:{start}-{end} 片段超过预算，未继续拆分')
        if any(u['meta']['name'] == 'main' for u in current): chunk['entry'] = True
        chunk['ffi'] = detect_c_runtime(chunk['text'])
        chunks.append(chunk); current, size, group = [], 0, None
    def standalone_type(unit):
        meta = unit['meta']
        return (meta.get('kind') in ('class', 'struct', 'union', 'enum')
                and not meta.get('container') and not meta.get('owner')
                and not unit.get('fragment'))

    for unit in units:
        if unit.get('incomplete'):
            warnings.append(f'{rel}:{unit["start"]}-{unit["end"]} 文件结尾声明不完整')
        if containers is not None and unit['meta'].get('container'):
            cname = unit['meta']['container']['name']
            containers.setdefault(cname, []).append({
                'path': rel, 'start': unit['start'], 'end': unit['end'],
                'text': unit['text'], 'meta': unit['meta']})
            continue
        key = unit_group(unit)
        if standalone_type(unit):
            emit()
            current, size, group = [unit], len(unit['text']), key
            emit()
            continue
        if current and (group != key or size + len(unit['text']) > budget):
            emit()
        if not current: group = key
        current.append(unit); size += len(unit['text'])
    emit()

def _attach_contracts(chunks):
    symbols = [{'name': u['name'], 'qualified': u.get('qualified', u['name']), 'kind': u['kind'],
                'chunk': c['id'], 'signature': u['signature'], 'scope': u.get('scope', []),
                'container': u.get('container')}
               for c in chunks for u in c['units']]
    for chunk in chunks:
        own = {u.get('qualified', u['name']) for u in chunk['units']}
        seen, externals = set(), []
        for item in symbols:
            key = item['qualified']
            if key in own or key in seen: continue
            seen.add(key); externals.append(item)
        chunk['contract'] = {
            'defines': [{'name': u['name'], 'qualified': u.get('qualified', u['name']), 'kind': u['kind'],
                         'signature': u['signature'], 'scope': u.get('scope', []),
                         'container': u.get('container')} for u in chunk['units']],
            'externals': externals,
            'entry': bool(chunk.get('entry')),
        }

def inspect_project(root, budget=12000):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or budget < 1000:
        raise ValueError('需要项目目录，片段字符预算至少 1000')
    files, chunks, warnings, containers = [], [], [], {}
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
                record['ffi'] = detect_c_runtime(text)
                for number, line in enumerate(lines, 1):
                    if len(line) > budget:
                        raise ValueError(f'{rel}:{number} 单行超预算，需要人工切分')
                _add_chunks(rel, text, budget, chunks, warnings, None)
            files.append(record)
    for cname, items in containers.items():
        items.sort(key=lambda i: (0 if (i['meta'].get('kind') in ('class', 'struct', 'union', 'enum') and not i['meta'].get('fragment')) else 1, i['path'], i['start']))
        merged_text = '\n'.join(i['text'] for i in items)
        chunk = {'id': len(chunks)+1, 'path': items[0]['path'], 'start': items[0]['start'], 'end': items[-1]['end'],
                 'text': merged_text,
                 'units': [dict(i['meta'], start=i['start'], end=i['end'], path=i['path']) for i in items],
                 'container': {'kind': 'class', 'name': cname}, 'merged': True,
                 'sources': [{'path': i['path'], 'start': i['start'], 'end': i['end']} for i in items]}
        chunk['ffi'] = detect_c_runtime(merged_text)
        chunks.append(chunk)
    if not chunks:
        raise ValueError('未找到 UTF-8 C++ 源文件')
    _attach_contracts(chunks)
    ffi_seen, ffi_boundaries = set(), []
    for source in files:
        for item in source.get('ffi', []):
            if item['symbol'] in ffi_seen:
                continue
            ffi_seen.add(item['symbol'])
            ffi_boundaries.append(item)
    return {'root': str(root), 'analysis': 'heuristic-not-clang', 'source_lines': sum(f.get('lines',0) for f in files),
            'files': files, 'chunks': chunks, 'warnings': warnings,
            'ffi_boundaries': ffi_boundaries, 'ffi_summary': summarize_c_runtime(ffi_boundaries),
            'limitations': ['包含依赖与类型名为正则启发式提取，不提供完整调用图或宏语义',
                            '按命名空间和类边界切分；内联方法进入 extend 片段，类骨架保留字段/构造/声明',
                            'C 运行时只做边界分类，不伪造 FFI；va_list、snprintf、FILE* 等必须显式处理',
                            '非精确 tokenizer 预算；资源仅清点，不自动迁移；尚不支持正式验收']}

def source_path_allowed(path, roots):
    """Return whether a repository-relative chunk path is inside an allowed source root."""
    raw = str(path or '').replace('\\', '/').strip()
    if not raw or raw.startswith('/') or re.match(r'^[A-Za-z]:', raw):
        return False
    parts = [part for part in raw.split('/') if part and part != '.']
    if not parts or any(part == '..' for part in parts):
        return False
    normalized = os.path.normcase('/'.join(parts)).replace('\\', '/')
    for root in roots or []:
        candidate = os.path.normcase(str(root or '').replace('\\', '/').strip('/')).replace('\\', '/')
        if candidate and (normalized == candidate or normalized.startswith(candidate + '/')):
            return True
    return False


def normalize_cangjie(code):
    """Apply deterministic fixes for known invalid Cangjie syntax from model output."""
    if not isinstance(code, str):
        return code
    code = re.sub(r'\babstract\s+func\b', 'func', code)
    code = re.sub(r'\bquote\b', 'quoteChar', code)
    return code


def _normalize_cangjie_target(target, static_collisions=False):
    """Deterministic inheritance hygiene after chunk generation.

    The model often drops `open` from base methods that subclasses override,
    lowers override visibility, or creates static/instance name collisions.
    These fixes are syntax-local and do not invent behavior.
    """
    target = Path(target)
    files = sorted((target/'src').glob('*.cj'))
    texts = {path: path.read_text(encoding='utf-8') for path in files}

    # `LibC` 等 ffi 符号在仓颉默认可见；模型多写的 `import std.ffi.*` 会触发
    # `not added as a dependency in cjpm.toml`，这里确定性剥离。
    for path, text in texts.items():
        cleaned = re.sub(r'^[ \t]*import\s+std\.ffi[^\n]*\n?', '', text, flags=re.M)
        cleaned = re.sub(r'^([ \t]*)((?:public |protected |internal |private )?)const\s+let\s+', r'\1\2let ', cleaned, flags=re.M)
        cleaned = re.sub(r'^([ \t]*)((?:public |protected |internal |private )?)const\s+', r'\1\2let ', cleaned, flags=re.M)
        if cleaned != text:
            texts[path] = cleaned

    parents, class_parents = set(), {}
    for text in texts.values():
        for line in text.splitlines():
            match = re.search(r'\bclass\s+(\w+)[^{<]*<:\s*([\w.]+)', line)
            if match:
                parents.add(match.group(2))
                class_parents[match.group(1)] = match.group(2)

    for path, text in texts.items():
        if not any(re.search(r'\bclass\s+' + re.escape(name) + r'\b', text) for name in parents):
            continue
        lines = []
        for line in text.splitlines(keepends=True):
            stripped = line.lstrip()
            if re.match(r'(?:public |protected |internal )?func\s+', stripped) and not re.match(
                r'(?:public |protected |internal )?(?:static |init|override |open )', stripped
            ):
                line = re.sub(r'^(\s*)(public |protected |internal )?func\s+',
                              lambda m: m.group(1) + (m.group(2) or '') + 'open func ', line)
            lines.append(line)
        texts[path] = ''.join(lines)

    class_methods = {}
    for text in texts.values():
        container = None
        for line in text.splitlines():
            match = re.search(r'\bclass\s+(\w+)', line)
            if match:
                container = match.group(1)
            elif re.search(r'^}', line):
                container = None
            if not container:
                continue
            match = re.search(
                r'^\s*(?:(public|protected|internal|private)\s+)?(?:open\s+)?(?:static\s+)?func\s+(\w+)', line)
            if match:
                class_methods.setdefault(container, {})[match.group(2)] = match.group(1) or 'internal'

    class_locations = {}
    for path, text in texts.items():
        for index, line in enumerate(text.splitlines()):
            match = re.search(r'\bclass\s+(\w+)', line)
            if match:
                class_locations[match.group(1)] = (path, index)

    overrides = {}
    for text in texts.values():
        container = None
        for line in text.splitlines():
            match = re.search(r'\bclass\s+(\w+)', line)
            if match:
                container = match.group(1)
            match = re.search(
                r'^\s*((?:public|protected|internal)\s+)?override\s+func\s+(\w+)\s*\((.*?)\)\s*:\s*([^{\n]+)', line)
            if match and container:
                parent = class_parents.get(container)
                if parent and match.group(2) not in class_methods.get(parent, {}):
                    visibility = match.group(1) or 'protected'
                    if visibility == 'private':
                        visibility = 'protected'
                    overrides.setdefault(parent, {})[match.group(2)] = (
                        visibility + 'open func ' + match.group(2) + '(' + match.group(3) + '): '
                        + match.group(4).strip() + ' { throw Exception("TODO") }')

    for parent, methods in overrides.items():
        location = class_locations.get(parent)
        if not location:
            continue
        path, start = location
        lines = texts[path].splitlines(keepends=True)
        depth, insert_at = 0, None
        for index in range(start, len(lines)):
            depth += lines[index].count('{') - lines[index].count('}')
            if index > start and depth <= 0:
                insert_at = index
                break
        if insert_at is None:
            continue
        lines[insert_at:insert_at] = ['    ' + method + '\n' for method in methods.values()]
        texts[path] = ''.join(lines)

    order = {'private': 0, 'internal': 1, 'protected': 2, 'public': 3}

    def required_visibility(child, base):
        return base if order.get(base, 1) > order.get(child, 1) else child

    for path, text in texts.items():
        container = None
        lines = []
        for line in text.splitlines(keepends=True):
            match = re.search(r'\bclass\s+(\w+)', line)
            if match:
                container = match.group(1)
            elif re.search(r'^}', line):
                container = None
            if container:
                child = class_parents.get(container)
                fm = re.search(
                    r'^(\s*)(?:(public|protected|internal|private)\s+)?((?:open\s+)?(?:static\s+)?func\s+)(\w+)(.*)$',
                    line)
                if fm and child and fm.group(4) in class_methods.get(child, {}):
                    wanted = required_visibility(fm.group(2) or 'internal', class_methods[child][fm.group(4)])
                    if wanted != (fm.group(2) or 'internal') and wanted != 'private':
                        newline = '\n' if line.endswith('\n') else ''
                        line = fm.group(1) + wanted + ' ' + fm.group(3) + fm.group(4) + fm.group(5) + newline
            lines.append(line)
        texts[path] = ''.join(lines)

    if static_collisions:
        methods = {}
        for text in texts.values():
            container = None
            for line in text.splitlines():
                match = re.search(r'\b(?:class|extend)\s+(\w+)', line)
                if match:
                    container = match.group(1)
                if container is None:
                    continue
                if re.search(r'^\s*(?:public |private |protected |internal )*static\s+func\s+(\w+)', line):
                    methods.setdefault(container, {'static': set(), 'instance': set()})['static'].add(
                        re.search(r'func\s+(\w+)', line).group(1))
                elif re.search(r'^\s*(?:public |private |protected |internal )*func\s+(\w+)', line):
                    methods.setdefault(container, {'static': set(), 'instance': set()})['instance'].add(
                        re.search(r'func\s+(\w+)', line).group(1))
        for path, text in texts.items():
            container = None
            lines = []
            for line in text.splitlines(keepends=True):
                match = re.search(r'\b(?:class|extend)\s+(\w+)', line)
                if match:
                    container = match.group(1)
                if container in methods:
                    fm = re.search(r'^(\s*(?:public |private |protected |internal )*static\s+func\s+)(\w+)(.*)$', line)
                    if fm and fm.group(2) in methods[container]['instance']:
                        line = fm.group(1) + fm.group(2) + 'Static' + fm.group(3)
                lines.append(line)
            texts[path] = ''.join(lines)

    for path, text in texts.items():
        path.write_text(text, encoding='utf-8')


def provider(config, messages, schema='code', source_path=None):
    if not config.get('approve_source_upload'):
        raise ValueError('未批准源码发送到模型服务')
    roots = config.get('allowed_source_roots') or []
    if roots and source_path is not None and not source_path_allowed(source_path, roots):
        raise ValueError('source_root_not_allowed: ' + str(source_path))
    url = config.get('endpoint','')
    if not url.startswith('https://'):
        raise ValueError('模型 endpoint 必须使用 HTTPS')
    key = os.environ.get(config.get('api_key_env','XDTRANC_API_KEY'))
    if not key:
        raise ValueError('缺少模型 API Key 环境变量')
    body = json.dumps({'model': config['model'], 'messages': messages, 'temperature': 0, 'max_tokens': config.get('max_output_tokens',32768)}).encode()
    req = urllib.request.Request(url, data=body, headers={'Content-Type':'application/json', 'Authorization':'Bearer '+key})
    # Do not follow redirects carrying source or credentials.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs): return None
    request_timeout = max(10, int(config.get('request_timeout_seconds', 120)))
    last = None
    for attempt in range(3):
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=request_timeout) as response:
                data = json.loads(response.read(4_000_001))
            break
        except (OSError, TimeoutError) as exc:
            last = exc
            if attempt == 2:
                raise
            time.sleep(4 * (attempt + 1))
    if last is not None and 'data' not in locals():
        raise last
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
        result['code'] = normalize_cangjie(result['code'])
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

def _summarize_tests(result):
    """Make a zero-test command visible as missing instead of passed."""
    if not isinstance(result, dict):
        return result
    text = _strip_ansi(result.get('stdout', '') + '\n' + result.get('stderr', ''))
    total_match = re.search(r'\bTOTAL\s*[=:]\s*(\d+)', text, re.I)
    failed_match = re.search(r'\bFAILED\s*[=:]\s*(\d+)', text, re.I)
    total = int(total_match.group(1)) if total_match else None
    failed = int(failed_match.group(1)) if failed_match else 0
    result['total'] = total
    result['failed'] = failed
    if result.get('status') == 'passed':
        if total is None or total == 0:
            result['status'] = 'missing'
            result['reason'] = 'no_tests_executed'
        elif failed > 0:
            result['status'] = 'failed'
            result['reason'] = f'{failed} test(s) failed'
    return result


def _enum_cangjie(chunk):
    """Generate simple C-style enums deterministically instead of trusting a model."""
    units = chunk.get('units') or []
    if len(units) != 1 or units[0].get('kind') != 'enum':
        return None
    text = chunk.get('text', '')
    match = re.search(r'\benum\s+(?:class\s+)?([A-Za-z_]\w*)\s*(?::[^\{]+)?\{(.*?)\}', text, re.S)
    if not match:
        return None
    name, body = match.group(1), match.group(2)
    names = []
    for part in body.split(','):
        part = part.split('//', 1)[0].strip()
        item = re.match(r'^([A-Za-z_]\w*)\b', part)
        if item and item.group(1) not in {'public', 'private', 'protected'}:
            names.append(item.group(1))
    if not names:
        return None
    lines = ['package migration', '', f'public enum {name} {{']
    lines.extend(f'    | {item}' for item in names)
    lines.append('}')
    return '\n'.join(lines) + '\n'


def _target_lines(target):
    return sum(len(p.read_text(encoding='utf-8').splitlines()) for p in (Path(target)/'src').glob('*.cj'))

def _error_line_ratio(diagnostics, target_lines):
    lines = {d['line'] for d in diagnostics if d.get('severity') == 'error' and d.get('line')}
    return round(len(lines) / target_lines, 4) if target_lines else None

def _extract_signatures(code, limit=30000):
    out = []
    for line in code.splitlines():
        s = line.strip()
        if re.match(r'(public|protected|internal|private)?\s*(open\s+)?(static\s+)?(class|struct|enum|interface|extend|func|var|let|init)\b', s):
            out.append(s[:160])
    return '\n'.join(out)[:limit]


def _param_count(params):
    depth, count, has_value = 0, 0, False
    for char in params:
        if char in '(<[':
            depth += 1
        elif char in ')>]':
            depth = max(0, depth - 1)
        elif char == ',' and depth == 0:
            count += 1
        elif not char.isspace():
            has_value = True
    return count + 1 if has_value else 0


def _api_signature_keys(code):
    """Public method identity: (name, parameter count).

    Deliberately ignores return type, parameter names/types, fields and private
    helpers.  The generated file can be reformatted and private helpers can be
    dropped without being reported as an interface drift.
    """
    found = []
    pattern = re.compile(
        r'^(?:public\s+)?(?:open\s+)?(?:static\s+)?(?:override\s+)?'
        r'(?P<kind>func|init)\s*(?P<name>[A-Za-z_]\w*)?\s*\((?P<params>[^)]*)\)'
    )
    for line in code.splitlines():
        text = line.strip()
        if re.match(r'(?:private|internal)\b', text):
            continue
        match = pattern.match(text)
        if not match:
            continue
        found.append(((match.group('name') or 'init'), _param_count(match.group('params'))))
    return found


def _signature_drift(skeleton, generated, mode='api'):
    """Return interface drift descriptions.

    ``strict`` keeps the old line-exact check.  ``api`` is the fill-mode
    default: public function name + parameter count must survive, while return
    types, parameter names/types, fields and private helpers may be rewritten.
    """
    if mode == 'strict':
        wanted = [line.strip() for line in _extract_signatures(skeleton).splitlines() if line.strip()]
        produced = {re.sub(r'\s+', ' ', line.strip()) for line in generated.splitlines() if line.strip()}
        return [line for line in wanted if re.sub(r'\s+', ' ', line) not in produced]
    wanted = _api_signature_keys(skeleton)
    produced = set(_api_signature_keys(generated))
    return [f'{name}/{count}' for name, count in wanted if (name, count) not in produced]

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
    referenced = {Path(d.get('file', '')).as_posix() for d in errors if d.get('file')}
    chosen = sorted(n for n in allowed if n in referenced) or sorted(allowed)
    sources = {n: (Path(target)/n).read_text(encoding='utf-8') for n in chosen}
    if sum(len(v) for v in sources.values()) > 60000:
        return {'status':'blocked', 'reason':'自动修复上下文超过 60000 字符，转人工'}
    sigs = []
    for n in sorted(allowed):
        if n in sources:
            continue
        try:
            text = (Path(target)/n).read_text(encoding='utf-8')
        except OSError:
            continue
        for line in text.splitlines():
            s = line.strip()
            if re.match(r'(public|protected|internal|private)?\s*(open\s+)?(static\s+)?(class|struct|enum|interface|extend|func|var|let|init)\b', s):
                sigs.append(n + ': ' + s[:160])
    sigs = '\n'.join(sigs)[:30000]
    round_no = _next_repair_round(output)
    repair_dir = Path(output)/f'repair-{round_no}'
    prompt = ('修复仓颉编译错误。只返回 JSON {"files":{"src/chunk_0001.cj":"完整替换文件"},"unsupported":[]}。\n'
              '只修改必要文件，不要新增文件，不要修改 cjpm.toml，不要改变业务语义。\n'
              '诊断（已去重）：' + json.dumps([{k:d.get(k) for k in ('file','line','column','category','message','context')} for d in errors][:20], ensure_ascii=False) + '\n'
              '当前源码：' + json.dumps(sources, ensure_ascii=False) + '\n'
              '其它文件现有签名（只读参考，缺方法时可修改对应文件）：\n' + sigs)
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
        frontend='heuristic', compile_commands=None, clang=None, fill_from=None):
    ensure_cangjie_on_path()
    config = config or {}
    root, output = Path(root).resolve(), Path(output).resolve()
    fill_source = fill_from or config.get('fill_from')
    fill_target = Path(fill_source).resolve() if fill_source else None
    if fill_target is not None:
        if (fill_target / 'target' / 'src').is_dir():
            fill_target = fill_target / 'target'
        if not (fill_target / 'src').is_dir():
            raise ValueError(f'填实模式骨架目录缺少 src/: {fill_target}')
    # Skeleton generation and fill must use the same chunk budget (e.g. 8000)
    # so a single model rewrite cannot drop methods from a large class.
    budget = int(config.get('chunk_budget') or budget)
    if output == root or output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError('输入与输出目录必须相互独立，不能嵌套')
    if output.exists():
        raise ValueError('输出目录已存在；请使用新的运行目录，保留历史记录')
    plan = inspect_project(root,budget)
    if fill_target is not None:
        expected = {f'chunk_{chunk["id"]:04d}.cj' for chunk in plan['chunks']}
        present = {path.name for path in (fill_target/'src').glob('*.cj')}
        missing = sorted(expected - present)
        if missing:
            raise ValueError(
                '骨架与当前 chunk 计划不一致，缺少 ' + ', '.join(missing[:8]) +
                (' ...' if len(missing) > 8 else '') +
                '；请用相同 chunk_budget 重新生成骨架')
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
    report = {'mode':mode, 'status':'analyzed', 'source_lines':plan['source_lines'], 'chunk_count':len(plan['chunks']), 'compile':{'status':'not_run'}, 'tests':{'status':'not_run'}, 'compile_error_line_ratio':None, 'test_failure_rate':None, 'formal_acceptance':False, 'unsupported':[], 'snapshots':[], 'limitations':plan['limitations'], 'frontend':plan.get('frontend'), 'project_model':plan.get('project_model'), 'ffi_boundaries':plan.get('ffi_boundaries', []), 'ffi_summary':plan.get('ffi_summary', [])}
    dump(output/'report.json',report)
    if mode == 'analyze': return report
    if mode != 'convert': raise ValueError('未知模式')
    if len(plan['chunks']) > int(config.get('max_chunks',100)):
        raise ValueError('项目片段数量超过配置预算')
    target = output/'target'; target.mkdir()
    (target/'src').mkdir()
    (target/'cjpm.toml').write_text('[package]\n  cjc-version = "1.0.0"\n  name = "migration"\n  description = "XDtranC generated project"\n  version = "0.1.0"\n  output-type = "executable"\n  src-dir = "src"\n',encoding='utf-8')
    if fill_target is not None:
        shutil.copytree(fill_target, target, dirs_exist_ok=True)
        shutil.copytree(fill_target, output/'skeleton')
        report['skeleton_source'] = str(fill_target)
        report['snapshots'].append('skeleton')
        report['fill'] = {'chunks': 0, 'filled': 0, 'signature_drift': 0, 'missing_skeleton': 0, 'todo_remaining': 0}
    report['limitations'].append('CJPM 配置为模板，需按实际 SDK 校验；多片段组合及测试迁移仍可能需要人工处理')
    contracts = [{'path':f['path'],'symbols':f.get('symbols',[]),'includes':f.get('includes',[])} for f in plan['files'] if f['kind']=='source']
    if plan.get('global_symbols'):
        contracts.append({'project_symbols': plan['global_symbols']})
    context = json.dumps(contracts,ensure_ascii=False)
    context_limit = int(config.get('max_context_chars', 20000))
    if len(context)>context_limit:
        report.update(status='blocked',reason=f'全局依赖上下文 {len(context)} 字符超过预算 {context_limit}，需要缩小项目范围')
        dump(output/'report.json', report); return report
    source_map=[]
    generated_sigs=[]
    skeleton_by_container={}
    if fill_target is not None:
        for skeleton_path in sorted((fill_target/'src').glob('*.cj')):
            generated_sigs.append(_extract_signatures(skeleton_path.read_text(encoding='utf-8')))
    try:
        for chunk in plan['chunks']:
            if len(chunk['text']) > int(config.get('max_chunk_chars', 32000)):
                reason = f"{chunk['path']}:{chunk['start']}-{chunk['end']} 片段 {len(chunk['text'])} 字符超过预算；未调用模型，避免截断或伪造"
                report['unsupported'].append({'path': chunk['path'], 'start': chunk['start'],
                                              'end': chunk['end'], 'reason': reason})
                name = f'src/chunk_{chunk["id"]:04d}.cj'
                (target/name).write_text('package migration\n\n// XDTRANCC_UNSUPPORTED_OVERSIZE: ' + reason + '\n', encoding='utf-8')
                source_map.append({'source': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                                   'target': name, 'mapping': 'unsupported-oversize'})
                dump(output/'source-map.json', source_map)
                continue
            contract = chunk.get('contract', {})
            fill_mode = fill_target is not None
            skeleton_mode = bool(config.get('skeleton_only')) and not fill_mode
            name = f'src/chunk_{chunk["id"]:04d}.cj'
            skeleton_code = None
            if not fill_mode:
                enum_code = _enum_cangjie(chunk)
                if enum_code:
                    (target/name).write_text(enum_code, encoding='utf-8')
                    source_map.append({'source': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                                       'target': name, 'mapping': 'enum-deterministic'})
                    continue
            if not fill_mode and chunk.get('fragment') == 'method':
                cname = (chunk.get('container') or {}).get('name')
                skeleton_code = skeleton_by_container.get(cname)
            if fill_mode:
                skeleton_path = fill_target/name
                if skeleton_path.is_file():
                    skeleton_code = skeleton_path.read_text(encoding='utf-8')
                else:
                    report['fill']['missing_skeleton'] += 1
                    report['unsupported'].append({
                        'path': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                        'reason': 'fill_skeleton_missing: ' + name})
                    source_map.append({'source': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                                       'target': name, 'mapping': 'fill-skeleton-missing'})
                    dump(output/'source-map.json', source_map)
                    continue
            if fill_mode:
                fill_rule = ('【填实模式】下面是已冻结的骨架文件。逐片段填实现：'
                             '只把方法体中的 throw Exception("TODO") 替换为真实实现；'
                             'package、imports、class/extend、字段、init、方法签名、返回类型、可见性必须逐行保留；'
                             '禁止新增、删除、重命名或改写签名；返回完整文件，不要只返回方法体。\n'
                             '骨架文件（签名契约）：\n```cangjie\n' + (skeleton_code or '')[:30000] + '\n```\n')
                skeleton_rule = ''
            elif skeleton_mode:
                cname = (chunk.get('container') or {}).get('name')
                if chunk.get('fragment') == 'skeleton':
                    skeleton_rule = ('【骨架模式】只生成 class ' + cname + ' 的声明、字段、init 和方法签名；'
                                     '不要生成 extend；方法体统一 throw Exception("TODO")。\n')
                elif cname:
                    skeleton_rule = ('【骨架模式】只生成 extend ' + cname + ' { ... }，只含方法签名；'
                                     '不要生成 class、字段、init 或继承声明；方法体统一 throw Exception("TODO")。\n')
                else:
                    skeleton_rule = ('【骨架模式】只生成顶层类型声明、字段和方法签名；'
                                     '方法体统一 throw Exception("TODO")，不写业务逻辑。\n')
                fill_rule = ''
            else:
                skeleton_rule = ''
                fill_rule = ''
            method_rule = ''
            if (not fill_mode and chunk.get('fragment') == 'method' and skeleton_code):
                cname = (chunk.get('container') or {}).get('name')
                method_rule = ('方法片段只能输出 `extend ' + cname + ' { ... }`；禁止重新声明 class ' + cname +
                               '、字段、init 或构造；字段与初始化已在骨架中，成员方法直接使用这些字段。\n'
                               '已有骨架：\n```cangjie\n' + skeleton_code[:24000] + '\n```\n')
            sig_block = ''
            if (skeleton_mode or fill_mode) and generated_sigs:
                sig_block = '已生成类型签名（返回类型必须一致，禁止改变）：\n' + '\n'.join(generated_sigs)[:30000] + '\n'
            placement = []
            if fill_mode:
                placement.append('这是填实片段：完整保留骨架中的 package、class/extend、字段、构造和方法签名，'
                                 '只替换 throw Exception("TODO") 的方法体；禁止用新签名覆盖骨架。')
            if chunk.get('scope'):
                placement.append('本片段来自 C++ 命名空间 ' + '::'.join(chunk['scope']) +
                                 '；输出仍为 package migration，不要生成 C++ namespace 语法。')
            container = chunk.get('container')
            if container and container.get('name'):
                if chunk.get('fragment') == 'skeleton':
                    placement.append('这是 ' + container['name'] + ' 的骨架片段：输出 class ' + container['name'] +
                                     '，保留字段、构造、声明和访问语义；不要在本片段实现 extend 方法。'
                                     '字段若被后续 extend 方法使用，必须使用包内可见性（默认/internal），不能生成 private。')
                else:
                    placement.append('这是 ' + container['name'] + ' 的成员片段：输出 extend ' + container['name'] +
                                     ' { ... }，只包含本片段成员；不要重复 class、字段或构造。'
                                     'Cangjie extend 中不能使用 override；virtual/override/final 成员必须保留在类骨架或标记 unsupported。'
                                     '无法放入 extend 的构造/析构必须明确说明。')
            ffi_rule = c_runtime_prompt(chunk.get('ffi', []))
            rules = ('本片段必须定义：' + json.dumps(contract.get('defines', []), ensure_ascii=False) + '\n'
                     '其它片段已定义、禁止重复声明：' + json.dumps(contract.get('externals', []), ensure_ascii=False) + '\n'
                     + ('本片段包含 main，必须完整实现 main 与全部测试。' if contract.get('entry') else '本片段不包含 main，禁止生成 main。') + '\n'
                     '跨片段调用必须按签名引用，不要重新声明。\n'
                     'C++ using namespace / namespace 不是仓颉 package import；禁止生成 import tinyxml2.* 之类的命名空间导入，所有片段同属 package migration。\n'
                     + '\n'.join(placement) + '\n'
                     + ffi_rule +
                     '仓颉语法约束：异常使用 error.message（Exception 没有 getMessage）；直接使用全局 println/eprintln，不要从 std.env 导入。'
                     '标识符命名必须避开仓颉关键字（例如 quote、var、let、type、match、case、open、override、foreign、unsafe），'
                     '冲突时使用 quoteChar 等后缀；但 open 作为成员修饰符表示可被子类 override，必须保留（如 public open func id()），'
                     '不要因为 open 是关键字就省略该修饰符。abstract class 中的抽象方法只写签名，不要添加 abstract 修饰。'
                     '集合 API 使用仓颉标准库：ArrayList 追加用 add（不是 append）；HashMap 用下标读写 map[key] 和 contains(key)，'
                     '不要用 put 或 containsKey；HashSet 用 add/contains。'
                     '浮点输出必须匹配 C++ std::cout 默认格式：最多 6 位有效数字并去掉尾随零，2.5 不能输出 2.500000；'
                     '不要直接插值 Float64，先定义 func fmtFloat(v: Float64): String 去掉尾随零再插值；契约已定义 fmtFloat 时直接复用。'
                     '条件编译 @When[...] 只能用于顶层声明，禁止出现在函数体内；C++ 断言/调试宏改写为普通 if 检查或省略。'
                     + fill_rule + skeleton_rule + method_rule + sig_block)
            prompt = ('将 C++ 片段迁移为仓颉，包名 migration。'
                      + ('只生成骨架，方法体一律 throw Exception("TODO")。' if skeleton_mode
                         else ('在已冻结的骨架上填实，逐行保留签名，只替换 throw Exception("TODO")。' if fill_mode
                               else '保持语义，不使用占位实现。'))
                      + '只返回 JSON {"code":"...","unsupported":[]}。'
                      '无法迁移时明确列出。输出将作为独立 .cj 文件。\n片段契约：\n' + rules +
                      '\n全局清单：' + context + '\n片段：' + json.dumps(chunk, ensure_ascii=False))
            result = provider(config,[{'role':'user','content':prompt}], source_path=chunk['path'])
            code = result['code']
            if fill_mode:
                report['fill']['chunks'] += 1
                drift = _signature_drift(skeleton_code, code, config.get('signature_check', 'api'))
                if drift:
                    report['fill']['signature_drift'] += 1
                    report['unsupported'].append({
                        'path': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                        'reason': 'signature_drift: ' + '; '.join(drift[:5])[:300]})
                    # 骨架签名是契约；生成结果改写签名时回退到骨架，避免静默破坏接口。
                    code = skeleton_code
                else:
                    report['fill']['filled'] += 1
                if 'throw Exception("TODO")' in code:
                    report['fill']['todo_remaining'] += code.count('throw Exception("TODO")')
            if not re.sub(r'package\s+migration', '', code).strip():
                report['unsupported'].append({
                    'path': chunk['path'], 'start': chunk['start'], 'end': chunk['end'],
                    'reason': '模型返回空实现'})
                code = ('package migration\n\n// XDTRANCC_EMPTY_CHUNK: '
                        + chunk['path'] + ':' + str(chunk['start']) + '-' + str(chunk['end']) + '\n')
            (target/name).write_text(code,encoding='utf-8')
            if chunk.get('fragment') == 'skeleton':
                cname = (chunk.get('container') or {}).get('name')
                if cname:
                    skeleton_by_container[cname] = code
            generated_sigs.append(_extract_signatures(code))
            source_map.append({'source':chunk['path'],'start':chunk['start'],'end':chunk['end'],'target':name,'mapping':'chunk-level'})
            report['unsupported'].extend(result['unsupported'])
            dump(output/'source-map.json',source_map)
        if config.get('normalize_inheritance'):
            _normalize_cangjie_target(target, static_collisions=bool(config.get('normalize_static_collisions')))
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
            report['tests']=_summarize_tests(command(config.get('test_argv'),target,approved))
        awaiting = any(r.get('status')=='awaiting_approval' for r in report.get('repairs', []))
        report['status']='needs_review' if report['compile']['status']=='passed' else ('needs_review' if awaiting else 'blocked')
        report['target_lines']=_target_lines(target)
        report['limitations'].append('命令退出码不是逐用例失败率；未冻结配对测试，不计算正式验收指标')
    except Exception as exc:
        report.update(status='failed',reason=type(exc).__name__+': '+str(exc)[:400])
    dump(output/'report.json',report)
    return report

def repair_output(output, config=None):
    ensure_cangjie_on_path()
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
        report['tests'] = _summarize_tests(command(config.get('test_argv'), target, approved))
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

def _enforce_approval(config, config_path):
    if not config.get('approval_ref'):
        return
    root = Path(__file__).resolve().parent.parent
    script = root/'scripts'/'preflight_convert.py'
    if not script.is_file():
        raise SystemExit('approval preflight missing: scripts/preflight_convert.py')
    proc = subprocess.run(
        [sys.executable, str(script), '--config', str(Path(config_path).resolve()), '--root', str(root)],
        capture_output=True, text=True, encoding='utf-8')
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout or '')
        sys.stderr.write(proc.stderr or '')
        raise SystemExit(2)

def fill_output(target, config=None):
    ensure_cangjie_on_path()
    config = config or {}
    target = Path(target).resolve(strict=True)
    plan_path = target/'plan.json'
    if not plan_path.exists():
        plan_path = target.parent/'plan.json'
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    plan_dir = plan_path.parent
    target = plan_dir/'target' if (plan_dir/'target').is_dir() else target
    done, skipped = [], []
    for chunk in plan['chunks']:
        name = f"src/chunk_{chunk['id']:04d}.cj"
        path = target/name
        if not path.exists():
            skipped.append(name)
            continue
        skeleton = path.read_text(encoding='utf-8')
        if 'throw Exception("TODO")' not in skeleton:
            continue
        source = chunk.get('text', '')[:20000]
        prompt = ('把下面仓颉骨架中的所有 throw Exception("TODO") 替换为真实实现。'
                  '必须保持类型名、字段、方法签名、继承完全不变，只填函数体。'
                  '只返回 JSON {"code":"...","unsupported":[]}。\n'
                  'C++ 原片段：\n' + source + '\n仓颉骨架：\n' + skeleton)
        try:
            result = provider(config, [{'role':'user','content':prompt}], source_path=chunk.get('path'))
        except Exception:
            skipped.append(name)
            continue
        code = result.get('code') or ''
        if not re.sub(r'package\s+migration', '', code).strip():
            skipped.append(name)
            continue
        path.write_text(code, encoding='utf-8')
        done.append(name)
    return {'mode':'fill', 'filled':len(done), 'skipped':skipped, 'files':done}

def main():
    p=argparse.ArgumentParser(description='C++ → 仓颉原型')
    p.add_argument('source', nargs='?')
    p.add_argument('output', nargs='?')
    p.add_argument('--mode',choices=['analyze','convert','repair','rollback','fill'],default='analyze')
    p.add_argument('--target')
    p.add_argument('--snapshot',default='S0')
    p.add_argument('--config'); p.add_argument('--budget',type=int,default=12000)
    p.add_argument('--frontend',choices=['auto','clang','heuristic'],default='auto')
    p.add_argument('--compile-commands'); p.add_argument('--clang')
    p.add_argument('--fill-from', help='skeleton target dir (or its parent) for fill mode')
    args=p.parse_args()
    config=json.loads(Path(args.config).read_text(encoding='utf-8-sig')) if args.config else {}
    if args.mode in {'convert','repair','fill'}:
        _enforce_approval(config,args.config)
    if args.mode == 'repair':
        if not args.target: p.error('repair 模式需要 --target')
        result=repair_output(args.target,config)
    elif args.mode == 'fill':
        if not args.target: p.error('fill 模式需要 --target')
        result=fill_output(args.target,config)
    elif args.mode == 'rollback':
        if not args.target: p.error('rollback 模式需要 --target')
        result=restore_snapshot(args.target,args.snapshot)
    else:
        if not args.source or not args.output: p.error('analyze/convert 模式需要 source 和 output')
        result=run(args.source,args.output,config,args.mode,args.budget,
                   args.frontend,args.compile_commands,args.clang,fill_from=args.fill_from)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result.get('status') in {'blocked','failed'} else 0

if __name__=='__main__': raise SystemExit(main())
