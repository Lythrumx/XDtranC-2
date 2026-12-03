"""Build a project-level model from Clang's JSON AST.

Design goals
------------
* No third-party Python dependencies: shell out to ``clang`` and parse
  ``-Xclang -ast-dump=json``.
* Keep the model small and stable enough to feed a migration planner.
* Degrade gracefully: if ``compile_commands.json`` or Clang is missing, the
  caller may fall back to the existing heuristic analyzer.

The model is deliberately conservative.  Call/type edges are resolved by name
and marked with a confidence field; they are useful for ordering work and
building prompts, not a replacement for a full Clang index.
"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 'xdtranc.project-model/1'

SOURCE_EXT = {'.cpp', '.cc', '.cxx', '.c++', '.h', '.hpp', '.hxx', '.hh'}
HEADER_EXT = {'.h', '.hpp', '.hxx', '.hh'}

BUILTIN_TOKENS = {
    'void', 'bool', 'char', 'wchar_t', 'char8_t', 'char16_t', 'char32_t',
    'short', 'int', 'long', 'float', 'double', 'signed', 'unsigned',
    'const', 'volatile', 'restrict', 'static', 'extern', 'inline', 'virtual',
    'public', 'private', 'protected', 'class', 'struct', 'union', 'enum',
    'typename', 'template', 'auto', 'decltype', 'noexcept', 'throw',
    'std', 'size_t', 'ptrdiff_t', 'nullptr_t', 'int8_t', 'int16_t', 'int32_t',
    'int64_t', 'uint8_t', 'uint16_t', 'uint32_t', 'uint64_t',
}

FUNCTION_KINDS = {
    'FunctionDecl': 'function',
    'CXXMethodDecl': 'method',
    'CXXConstructorDecl': 'constructor',
    'CXXDestructorDecl': 'destructor',
    'CXXConversionDecl': 'method',
}

CALL_KINDS = {'CallExpr', 'CXXMemberCallExpr', 'CXXOperatorCallExpr'}


class FrontendError(RuntimeError):
    """Raised when the Clang frontend cannot produce a model."""


def _normcase(value: str) -> str:
    return os.path.normcase(str(value))


def find_clang(explicit: str | None = None) -> Path | None:
    """Locate a Clang C++ driver without relying on the caller's PATH."""
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get('CLANG')
    if env:
        candidates.append(env)
    for name in ('clang++.exe', 'clang.exe', 'clang++', 'clang'):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    candidates.extend([
        r'C:\Program Files\LLVM\bin\clang++.exe',
        r'C:\Program Files\LLVM\bin\clang.exe',
        r'C:\Program Files (x86)\LLVM\bin\clang++.exe',
    ])
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            return path.resolve()
    return None


def find_compile_commands(root: Path, explicit: str | None = None) -> Path | None:
    """Find a compilation database, preferring the project root."""
    root = Path(root).resolve()
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            # Prefer a path relative to the caller's cwd, then the project.
            candidate = Path.cwd() / path
            path = candidate if candidate.is_file() else root / path
        if path.is_file():
            return path.resolve()
        return None
    for relative in ('compile_commands.json', 'build/compile_commands.json',
                     'cmake-build-debug/compile_commands.json',
                     'cmake-build-release/compile_commands.json'):
        path = root / relative
        if path.is_file():
            return path.resolve()
    # Bounded recursive search: avoid walking node_modules/build trees forever.
    for path in root.rglob('compile_commands.json'):
        try:
            depth = len(path.relative_to(root).parts)
        except ValueError:
            continue
        if depth <= 3 and 'node_modules' not in path.parts:
            return path.resolve()
    return None


def _split_command(command: str) -> list[str]:
    """Split a Windows command line exactly as the C runtime would.

    ``shlex`` does not handle ``-I"C:/path with spaces"`` correctly because the
    quote starts in the middle of a token.  CMake emits exactly that form on
    Windows, so use the platform parser when available.
    """
    if os.name == 'nt':
        try:
            shell32 = ctypes.windll.shell32
            shell32.CommandLineToArgvW.argtypes = [
                ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
            shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
            argc = ctypes.c_int()
            argv = shell32.CommandLineToArgvW(
                ctypes.c_wchar_p(command), ctypes.byref(argc))
            if argv:
                try:
                    return [argv[i] for i in range(argc.value)]
                finally:
                    ctypes.windll.kernel32.LocalFree(
                        ctypes.cast(argv, ctypes.c_void_p))
        except (AttributeError, OSError):
            pass
    try:
        parts = shlex.split(command, posix=False)
    except ValueError:
        parts = command.split()
    cleaned = []
    for part in parts:
        if len(part) >= 2 and part[0] == part[-1] == '"':
            part = part[1:-1]
        if len(part) >= 2 and part[0] == part[-1] == "'":
            part = part[1:-1]
        cleaned.append(part)
    return cleaned


def load_compile_commands(path: Path, root: Path) -> list[dict]:
    """Load and normalize compilation database entries.

    Returns entries with ``directory`` (absolute), ``file`` (absolute) and
    ``arguments`` (list, compiler included).  Entries outside ``root`` and
    non-C++ files are ignored.
    """
    root = Path(root).resolve()
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, json.JSONDecodeError) as exc:
        raise FrontendError(f'cannot read compile_commands.json: {exc}') from exc
    if not isinstance(raw, list):
        raise FrontendError('compile_commands.json must contain a JSON array')

    entries: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        file_value = item.get('file')
        if not file_value:
            continue
        directory = Path(item.get('directory') or root).resolve()
        source = Path(file_value)
        if not source.is_absolute():
            source = directory / source
        try:
            source = source.resolve()
        except OSError:
            continue
        if source.suffix.lower() not in SOURCE_EXT:
            continue
        if root != source and root not in source.parents:
            continue
        key = _normcase(source)
        if key in seen:
            continue
        seen.add(key)
        arguments = item.get('arguments')
        if isinstance(arguments, list):
            arguments = [str(x) for x in arguments]
        elif item.get('command'):
            arguments = _split_command(str(item['command']))
        else:
            arguments = []
        entries.append({
            'directory': directory,
            'file': source,
            'arguments': arguments,
        })
    entries.sort(key=lambda item: _normcase(item['file']))
    return entries


def _is_msvc_flag(arg: str) -> bool:
    return arg.startswith('/') and not arg.startswith('//')


def compile_arguments(entry: dict) -> list[str]:
    """Clean a compilation entry into arguments usable by libclang/clang."""
    args = list(entry.get('arguments') or [])
    if args and re.search(r'(^|[\\/])(clang|clang\+\+|clang-cl)(\.exe)?$', args[0], re.I):
        args = args[1:]
    out: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        low = arg.lower()
        # Drop output/dependency-generation flags and their operands.
        if low in ('-o', '/fo', '/fe', '/fd', '-mf'):
            i += 2
            continue
        if low.startswith('/fo') or low.startswith('/fe') or low.startswith('/fd'):
            i += 1
            continue
        if low in ('-c', '/c', '/fs', '/mp', '/nologo', '/showincludes',
                   '-md', '-mmd', '-mp', '-mt'):
            i += 1
            continue
        if low.startswith('/std:'):
            out.append('-std=' + arg.split(':', 1)[1])
            i += 1
            continue
        if low == '/i':
            out.append('-I')
            i += 1
            continue
        if low.startswith('/i'):
            out.append('-I' + arg[2:])
            i += 1
            continue
        if low == '/d':
            out.append('-D')
            i += 1
            continue
        if low.startswith('/d'):
            out.append('-D' + arg[2:])
            i += 1
            continue
        if low in ('/ehsc', '/eha', '/ehs'):
            out.append('-fexceptions')
            i += 1
            continue
        if _is_msvc_flag(arg):
            # Warnings, optimization, runtime and conformance flags are not
            # needed for an AST dump and often confuse clang++.
            i += 1
            continue
        out.append(arg)
        i += 1
    if not any(a == '-std' or a.startswith('-std=') for a in out):
        out.append('-std=c++17')
    return out


def clang_arguments(entry: dict) -> list[str]:
    """Convert a compilation entry into ``clang -fsyntax-only`` arguments."""
    out = compile_arguments(entry)
    out.extend([
        '-fsyntax-only',
        '-Xclang', '-ast-dump=json',
        '-Wno-everything',
        '-ferror-limit=0',
        '-fno-color-diagnostics',
    ])
    return out


def _run_ast(clang: Path, entry: dict, timeout: int = 180) -> tuple[dict | None, str, int]:
    command = [str(clang), *clang_arguments(entry)]
    try:
        proc = subprocess.run(
            command,
            cwd=str(entry['directory']),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f'{type(exc).__name__}: {exc}', -1
    stdout = proc.stdout.decode('utf-8', errors='replace')
    stderr = proc.stderr.decode('utf-8', errors='replace')
    start = stdout.find('{')
    if start < 0:
        return None, (stderr or stdout)[:4000], proc.returncode
    try:
        ast = json.loads(stdout[start:])
    except json.JSONDecodeError as exc:
        return None, f'AST JSON parse failed: {exc}; {stderr[:1000]}', proc.returncode
    if not isinstance(ast, dict):
        return None, 'AST dump did not return a JSON object', proc.returncode
    return ast, stderr[:4000], proc.returncode


def _project_rel(value: str | None, root: Path, base: Path | None = None) -> str | None:
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = (base or root) / path
    try:
        path = path.resolve()
    except OSError:
        return None
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def _location(node: dict, root: Path, base: Path | None, entry_file: str) -> tuple[str | None, int | None]:
    loc = node.get('loc')
    if not loc and isinstance(node.get('range'), dict):
        loc = node['range'].get('begin')
    saw_file = False
    for _ in range(8):
        if not isinstance(loc, dict):
            break
        if loc.get('file'):
            saw_file = True
            # A file outside the project (system header) must not be
            # attributed to the translation unit.
            return _project_rel(loc['file'], root, base), loc.get('line')
        if isinstance(loc.get('expansionLoc'), dict):
            loc = loc['expansionLoc']
            continue
        if isinstance(loc.get('spellingLoc'), dict):
            loc = loc['spellingLoc']
            continue
        break
    if saw_file:
        return None, None
    # Clang often inherits the file from a previous declaration and keeps
    # only the line/column on the current node.  That is still a project
    # location; only location-less builtins stay unattributed.
    if isinstance(loc, dict) and loc.get('line'):
        return entry_file, loc.get('line')
    return entry_file, None


def _type_tokens(qual_type: str | None) -> list[str]:
    if not qual_type:
        return []
    tokens = re.findall(r'[A-Za-z_]\w*', qual_type)
    return [token for token in tokens if token not in BUILTIN_TOKENS and len(token) > 1]


def _find_reference(node: dict, depth: int = 0) -> dict | None:
    """Find the referenced declaration under a call expression."""
    if not isinstance(node, dict) or depth > 4:
        return None
    if node.get('kind') in ('DeclRefExpr', 'MemberExpr'):
        reference = node.get('referencedDecl')
        if reference:
            return reference
    for child in node.get('inner') or []:
        reference = _find_reference(child, depth + 1)
        if reference:
            return reference
    return None


class _Builder:
    def __init__(self, root: Path):
        self.root = root
        self.symbols: dict[str, dict] = {}
        self.raw_edges: list[dict] = []
        self.includes: list[dict] = []
        self.files: dict[str, dict] = {}

    def add(self, ast: dict, entry_file: str) -> None:
        self._walk(ast, [], None, None, entry_file)

    def _add_file(self, path: str | None, kind: str | None = None) -> None:
        if not path or path.startswith('<'):
            return
        suffix = Path(path).suffix.lower()
        file_kind = kind or ('source' if suffix not in HEADER_EXT else 'header')
        record = self.files.setdefault(path, {
            'path': path,
            'kind': file_kind,
            'includes': [],
            'lines': None,
        })
        if record['kind'] != 'source' and file_kind == 'source':
            record['kind'] = 'source'

    def _add_symbol(self, symbol: dict) -> None:
        if not symbol.get('file') or symbol.get('line') is None:
            return
        key = symbol['id']
        existing = self.symbols.get(key)
        if existing is None:
            self.symbols[key] = symbol
            self._add_file(symbol.get('file'), None)
            return
        declarations = existing.setdefault('declarations', [])
        for declaration in symbol.get('declarations', []):
            if declaration not in declarations:
                declarations.append(declaration)
        if symbol.get('complete'):
            existing['complete'] = True
        for field in symbol.get('fields', []):
            if field not in existing.setdefault('fields', []):
                existing['fields'].append(field)
        for base in symbol.get('bases', []):
            if base not in existing.setdefault('bases', []):
                existing['bases'].append(base)
        if not existing.get('signature') and symbol.get('signature'):
            existing['signature'] = symbol['signature']
        if not existing.get('type') and symbol.get('type'):
            existing['type'] = symbol['type']

    def _walk(self, node: dict, namespace: list[str], record: str | None,
              function: str | None, entry_file: str) -> None:
        if not isinstance(node, dict):
            return
        kind = node.get('kind')
        inner = node.get('inner') if isinstance(node.get('inner'), list) else []

        if kind == 'NamespaceDecl':
            name = node.get('name') or ''
            child_ns = namespace + ([name] if name else [])
            for child in inner:
                self._walk(child, child_ns, record, function, entry_file)
            return

        if kind in ('LinkageSpecDecl', 'ExportDecl'):
            for child in inner:
                self._walk(child, namespace, record, function, entry_file)
            return

        if kind == 'CXXRecordDecl':
            name = node.get('name')
            if not name or not node.get('completeDefinition'):
                return
            qualified = '::'.join(namespace + [name]) if not record else f'{record}::{name}'
            file, line = _location(node, self.root, None, entry_file)
            if file is None:
                return
            tag = node.get('tagUsed') or 'class'
            symbol = {
                'id': f'record:{qualified}',
                'kind': tag if tag in ('class', 'struct', 'union') else 'class',
                'kind_group': 'record',
                'name': name,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'bases': [],
                'fields': [],
                'complete': True,
            }
            for base in node.get('bases') or []:
                if not isinstance(base, dict):
                    continue
                base_type = (base.get('type') or {}).get('qualType')
                if base_type:
                    symbol['bases'].append({
                        'type': base_type,
                        'access': base.get('access'),
                    })
                    self.raw_edges.append({
                        'from': symbol['id'], 'target': base_type,
                        'kind': 'inherit', 'confidence': 'name',
                    })
            for child in inner:
                if child.get('kind') == 'FieldDecl' and child.get('name'):
                    field_type = (child.get('type') or {}).get('qualType')
                    symbol['fields'].append({
                        'name': child.get('name'),
                        'type': field_type,
                        'access': child.get('access'),
                    })
                    for token in _type_tokens(field_type):
                        self.raw_edges.append({
                            'from': symbol['id'], 'target': token,
                            'kind': 'field_type', 'confidence': 'name',
                        })
            self._add_symbol(symbol)
            for child in inner:
                self._walk(child, namespace, qualified, function, entry_file)
            return

        if kind == 'ClassTemplateDecl':
            for child in inner:
                self._walk(child, namespace, record, function, entry_file)
            return

        if kind in FUNCTION_KINDS:
            name = node.get('name')
            if not name or node.get('isImplicit'):
                return
            if record:
                qualified = f'{record}::{name}'
            else:
                qualified = '::'.join(namespace + [name])
            qual_type = (node.get('type') or {}).get('qualType') or ''
            params = []
            for child in inner:
                if child.get('kind') == 'ParmVarDecl':
                    params.append({
                        'name': child.get('name'),
                        'type': (child.get('type') or {}).get('qualType'),
                    })
            file, line = _location(node, self.root, None, entry_file)
            if file is None:
                return
            symbol_id = f'function:{qualified}'
            if qual_type:
                symbol_id += f'#{qual_type}'
            symbol = {
                'id': symbol_id,
                'kind': FUNCTION_KINDS[kind],
                'kind_group': 'function',
                'name': name,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'type': qual_type,
                'signature': qual_type,
                'params': params,
                'storage_class': node.get('storageClass'),
                'virtual': bool(node.get('virtual')),
                'access': node.get('access'),
            }
            self._add_symbol(symbol)
            for param in params:
                for token in _type_tokens(param.get('type')):
                    self.raw_edges.append({
                        'from': symbol_id, 'target': token,
                        'kind': 'param_type', 'confidence': 'name',
                    })
            for token in _type_tokens(qual_type):
                self.raw_edges.append({
                    'from': symbol_id, 'target': token,
                    'kind': 'return_type', 'confidence': 'name',
                })
            for child in inner:
                if child.get('kind') == 'ParmVarDecl':
                    continue
                self._walk(child, namespace, record, symbol_id, entry_file)
            return

        if kind == 'FunctionTemplateDecl':
            for child in inner:
                self._walk(child, namespace, record, function, entry_file)
            return

        if kind == 'EnumDecl':
            name = node.get('name')
            if not name:
                return
            qualified = f'{record}::{name}' if record else '::'.join(namespace + [name])
            file, line = _location(node, self.root, None, entry_file)
            if file is None:
                return
            underlying = (node.get('fixedUnderlyingType') or {}).get('qualType')
            if not underlying:
                underlying = (node.get('integerType') or {}).get('qualType')
            constants = [child.get('name') for child in inner
                         if child.get('kind') == 'EnumConstantDecl' and child.get('name')]
            self._add_symbol({
                'id': f'enum:{qualified}',
                'kind': 'enum',
                'kind_group': 'enum',
                'name': name,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'underlying': underlying,
                'constants': constants,
            })
            return

        if kind in ('TypedefDecl', 'TypeAliasDecl'):
            name = node.get('name')
            if not name:
                return
            qualified = f'{record}::{name}' if record else '::'.join(namespace + [name])
            file, line = _location(node, self.root, None, entry_file)
            if file is None:
                return
            underlying = (node.get('type') or {}).get('qualType')
            self._add_symbol({
                'id': f'typedef:{qualified}',
                'kind': 'typedef',
                'kind_group': 'typedef',
                'name': name,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'underlying': underlying,
            })
            for token in _type_tokens(underlying):
                self.raw_edges.append({
                    'from': f'typedef:{qualified}', 'target': token,
                    'kind': 'type_alias', 'confidence': 'name',
                })
            return

        if kind == 'VarDecl':
            name = node.get('name')
            if not name or record or function or node.get('parm'):
                return
            if node.get('storageClass') not in ('static', 'extern', None):
                return
            qualified = '::'.join(namespace + [name])
            file, line = _location(node, self.root, None, entry_file)
            if file is None:
                return
            var_type = (node.get('type') or {}).get('qualType')
            self._add_symbol({
                'id': f'variable:{qualified}',
                'kind': 'variable',
                'kind_group': 'variable',
                'name': name,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'type': var_type,
                'storage_class': node.get('storageClass'),
            })
            for token in _type_tokens(var_type):
                self.raw_edges.append({
                    'from': f'variable:{qualified}', 'target': token,
                    'kind': 'variable_type', 'confidence': 'name',
                })
            return

        if kind == 'InclusionDirective':
            included = node.get('includedFile')
            includer, _ = _location(node, self.root, None, entry_file)
            if includer and included:
                base = (self.root / includer).parent
                target = _project_rel(included, self.root, base)
                if target and target != includer:
                    self.includes.append({
                        'from': includer,
                        'to': target,
                        'kind': 'include',
                        'confidence': 'clang',
                    })
                    self.files.setdefault(includer, {
                        'path': includer, 'kind': 'source', 'includes': [], 'lines': None,
                    })['includes'].append(target)
                    self._add_file(target)
            return

        if kind in CALL_KINDS:
            reference = node.get('referencedDecl')
            if not reference:
                reference = _find_reference(node)
            if reference and function:
                target = reference.get('name')
                if target:
                    self.raw_edges.append({
                        'from': function,
                        'target': target,
                        'kind': 'call',
                        'confidence': 'name',
                        'callee_kind': reference.get('kind'),
                    })
            for child in inner:
                self._walk(child, namespace, record, function, entry_file)
            return

        for child in inner:
            self._walk(child, namespace, record, function, entry_file)

    def finish(self, entries: list[dict], compile_commands: Path, clang: Path,
               version: str, translation_units: list[dict]) -> dict:
        index: dict[str, list[dict]] = {}
        for symbol in self.symbols.values():
            index.setdefault(symbol['name'], []).append(symbol)
            index.setdefault(symbol['qualified_name'], []).append(symbol)

        def resolve(target: str | None) -> dict | None:
            if not target:
                return None
            text = target.strip()
            if text in index:
                return sorted(index[text], key=lambda item: item['id'])[0]
            for token in reversed(_type_tokens(text)):
                if token in index:
                    return sorted(index[token], key=lambda item: item['id'])[0]
            return None

        dependencies = list(self.includes)
        seen = {(edge['from'], edge['to'], edge['kind']) for edge in dependencies}
        unresolved = 0
        for edge in self.raw_edges:
            if edge.get('from') not in self.symbols:
                continue
            target_symbol = resolve(edge.get('target'))
            if target_symbol is None:
                unresolved += 1
                continue
            if target_symbol['id'] == edge['from']:
                continue
            key = (edge['from'], target_symbol['id'], edge['kind'])
            if key in seen:
                continue
            seen.add(key)
            dependencies.append({
                'from': edge['from'],
                'to': target_symbol['id'],
                'kind': edge['kind'],
                'confidence': edge.get('confidence', 'name'),
            })

        for path, record in self.files.items():
            try:
                raw = (self.root / path).read_bytes()
                record['bytes'] = len(raw)
                record['lines'] = raw.count(b'\n') + 1
            except OSError:
                record['bytes'] = None
                record['lines'] = None
            record['includes'] = sorted(set(record.get('includes', [])))

        symbols = sorted(self.symbols.values(), key=lambda item: item['id'])
        types = []
        for symbol in symbols:
            if symbol['kind_group'] == 'record':
                types.append({
                    'name': symbol['qualified_name'],
                    'kind': symbol['kind'],
                    'bases': symbol.get('bases', []),
                    'fields': symbol.get('fields', []),
                })
            elif symbol['kind_group'] in ('enum', 'typedef'):
                types.append({
                    'name': symbol['qualified_name'],
                    'kind': symbol['kind'],
                    'underlying': symbol.get('underlying'),
                })

        return {
            'schema': SCHEMA,
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'root': str(self.root),
            'frontend': {
                'name': 'clang',
                'version': version,
                'clang': str(clang),
                'fallback': False,
                'reason': None,
            },
            'compile_commands': str(compile_commands),
            'translation_units': translation_units,
            'files': sorted(self.files.values(), key=lambda item: item['path']),
            'symbols': symbols,
            'types': types,
            'dependencies': sorted(dependencies, key=lambda item: (item['from'], item['kind'], item['to'])),
            'diagnostics': [tu for tu in translation_units if tu.get('status') != 'ok'],
            'limitations': [
                'Clang AST 仅覆盖 compile_commands.json 中列出的翻译单元；未列出的文件不会进入模型。',
                '调用边和类型边按名称解析；重载、同名类型和模板实例可能存在歧义，置信度为 name。',
                '宏展开后的语义由 Clang 处理，但模板实例化与隐式生成代码未完全展开到模型中。',
            ],
            'stats': {
                'translation_units': len(translation_units),
                'files': len(self.files),
                'symbols': len(symbols),
                'types': len(types),
                'dependencies': len(dependencies),
                'unresolved_edges': unresolved,
            },
        }


def _load_engine():
    """Import engine.py without requiring the caller's sys.path layout."""
    try:
        from xdtranc import engine
        return engine
    except ImportError:
        path = Path(__file__).resolve().parent.parent / 'engine.py'
        spec = importlib.util.spec_from_file_location('xdtranc_engine_fallback', path)
        if spec is None or spec.loader is None:
            raise FrontendError('cannot load xdtranc/engine.py for fallback')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def heuristic_model(root: Path, reason: str) -> dict:
    """Build a reduced model using the existing regex/heuristic analyzer."""
    root = Path(root).resolve()
    try:
        engine = _load_engine()
        plan = engine.inspect_project(root, 12000)
    except Exception as exc:  # noqa: BLE001 - fallback must be best-effort
        raise FrontendError(f'heuristic fallback failed: {exc}') from exc

    files = []
    symbols = []
    dependencies = []
    paths = [item['path'] for item in plan.get('files', [])]
    for item in plan.get('files', []):
        files.append({
            'path': item['path'],
            'kind': item.get('kind', 'resource'),
            'includes': list(item.get('includes', [])),
            'lines': item.get('lines'),
            'bytes': item.get('bytes'),
        })
        for name in item.get('symbols', []):
            symbols.append({
                'id': f'record:{name}',
                'kind': 'record',
                'kind_group': 'record',
                'name': name,
                'qualified_name': name,
                'file': item['path'],
                'line': None,
                'declarations': [{'file': item['path'], 'line': None}],
                'complete': False,
            })
        for include in item.get('includes', []):
            candidates = [path for path in paths
                          if path == include or path.endswith('/' + include)
                          or Path(path).name == include]
            if candidates:
                dependencies.append({
                    'from': item['path'],
                    'to': candidates[0],
                    'kind': 'include',
                    'confidence': 'heuristic',
                })

    return {
        'schema': SCHEMA,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'root': str(root),
        'frontend': {
            'name': 'heuristic',
            'version': None,
            'clang': None,
            'fallback': True,
            'reason': reason,
        },
        'compile_commands': None,
        'translation_units': [],
        'files': files,
        'symbols': symbols,
        'types': [
            {'name': symbol['qualified_name'], 'kind': symbol['kind']}
            for symbol in symbols
        ],
        'dependencies': dependencies,
        'diagnostics': [],
        'limitations': list(plan.get('limitations', [])) + [
            f'Heuristic fallback: {reason}',
            'Fallback 模型没有类型、调用关系和跨文件签名，仅用于保持流程可用。',
        ],
        'stats': {
            'translation_units': 0,
            'files': len(files),
            'symbols': len(symbols),
            'types': len(symbols),
            'dependencies': len(dependencies),
            'unresolved_edges': 0,
        },
    }


def _clang_version(clang: Path) -> str:
    try:
        proc = subprocess.run([str(clang), '--version'], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=20)
        text = proc.stdout.decode('utf-8', errors='replace').strip()
        return text.splitlines()[0] if text else 'unknown'
    except (OSError, subprocess.TimeoutExpired):
        return 'unknown'


def analyze_project(root: str | Path, compile_commands: str | None = None,
                    clang: str | None = None, fallback: str = 'heuristic',
                    timeout: int = 180) -> dict:
    """Analyze a project and return a project model.

    ``fallback`` is ``'heuristic'`` (return the legacy model on missing
    prerequisites) or ``'error'`` (raise ``FrontendError``).
    """
    root = Path(root).resolve()
    if not root.is_dir():
        raise FrontendError(f'project root does not exist: {root}')

    def fail(reason: str) -> dict:
        if fallback == 'error':
            raise FrontendError(reason)
        return heuristic_model(root, reason)

    database = find_compile_commands(root, compile_commands)
    if database is None:
        return fail('compile_commands.json not found')
    clang_path = find_clang(clang)
    if clang_path is None:
        return fail('clang not found; install LLVM or pass --clang')
    entries = load_compile_commands(database, root)
    if not entries:
        return fail('compile_commands.json has no C++ entries inside the project')

    started = time.time()
    version = _clang_version(clang_path)
    try:
        from .libclang_frontend import analyze_with_libclang
        model = analyze_with_libclang(root, entries, database, clang_path,
                                      version, timeout)
        if model is not None:
            model['stats']['duration_seconds'] = round(time.time() - started, 2)
            return model
    except Exception:  # noqa: BLE001 - JSON backend is the fallback
        pass

    builder = _Builder(root)
    translation_units = []
    ok_count = 0
    for entry in entries:
        relative = _project_rel(str(entry['file']), root) or str(entry['file'])
        ast, diagnostics, returncode = _run_ast(clang_path, entry, timeout)
        if ast is not None:
            ok_count += 1
            builder.add(ast, relative)
            translation_units.append({
                'file': relative,
                'status': 'ok',
                'returncode': returncode,
                'diagnostics': diagnostics,
            })
        else:
            translation_units.append({
                'file': relative,
                'status': 'failed',
                'returncode': returncode,
                'diagnostics': diagnostics,
            })

    if ok_count == 0:
        return fail('clang produced no parseable AST for any translation unit')

    model = builder.finish(entries, database, clang_path, version, translation_units)
    model['frontend']['backend'] = 'json-ast'
    model['stats']['duration_seconds'] = round(time.time() - started, 2)
    model['stats']['ok_translation_units'] = ok_count
    return model
