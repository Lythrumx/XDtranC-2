"""libclang cursor backend.

The JSON AST dump is useful as a dependency-free fallback, but a translation
unit that includes the C++ standard library can produce hundreds of megabytes
of JSON.  libclang lets us walk only the declarations that live inside the
project, which keeps the model small and the analysis fast.

This module is optional.  ``clang_frontend.analyze_project`` falls back to the
JSON implementation when the ``libclang`` Python package is unavailable.
"""
from __future__ import annotations

from pathlib import Path

from .clang_frontend import _Builder, _project_rel, _type_tokens, compile_arguments


def _configure_library(cindex, clang: Path) -> None:
    """Point the bindings at the libclang shipped with the selected LLVM."""
    if getattr(cindex.Config, 'loaded', False):
        return
    candidates = [
        Path(clang).parent / 'libclang.dll',
        Path(r'C:\Program Files\LLVM\bin\libclang.dll'),
    ]
    for candidate in candidates:
        if candidate.is_file():
            try:
                cindex.Config.set_library_file(str(candidate))
            except Exception:  # noqa: BLE001 - fall back to package default
                pass
            return


def _qualified(cursor, cindex) -> str:
    parts = []
    current = cursor
    for _ in range(32):
        if current is None or current.kind == cindex.CursorKind.TRANSLATION_UNIT:
            break
        name = current.spelling
        if name:
            parts.append(name)
        try:
            current = current.semantic_parent
        except Exception:  # noqa: BLE001
            break
    return '::'.join(reversed(parts))


def analyze_with_libclang(root: Path, entries: list[dict], compile_commands: Path,
                          clang: Path, version: str, timeout: int = 180) -> dict | None:
    try:
        from clang import cindex
    except ImportError:
        return None

    _configure_library(cindex, clang)
    try:
        index = cindex.Index.create()
    except Exception:  # noqa: BLE001 - bindings or DLL not usable
        return None

    kind = cindex.CursorKind
    record_kinds = {
        kind.CLASS_DECL, kind.STRUCT_DECL, kind.UNION_DECL,
        kind.CLASS_TEMPLATE, kind.CLASS_TEMPLATE_PARTIAL_SPECIALIZATION,
    }
    function_kinds = {
        kind.FUNCTION_DECL, kind.CXX_METHOD, kind.CONSTRUCTOR,
        kind.DESTRUCTOR, kind.CONVERSION_FUNCTION, kind.FUNCTION_TEMPLATE,
    }
    macro_kinds = {kind.MACRO_DEFINITION, kind.MACRO_INSTANTIATION}
    options = cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD
    if hasattr(cindex.TranslationUnit, 'PARSE_KEEP_GOING'):
        options |= cindex.TranslationUnit.PARSE_KEEP_GOING

    builder = _Builder(root)
    translation_units: list[dict] = []
    symbols_before = 0

    def location(cursor):
        try:
            loc = cursor.location
            file = loc.file
        except Exception:  # noqa: BLE001
            return None, None
        if file is None:
            return None, None
        return _project_rel(file.name, root), loc.line

    def access(cursor) -> str | None:
        try:
            value = cursor.access_specifier
        except Exception:  # noqa: BLE001
            return None
        name = getattr(value, 'name', '').lower()
        return name if name in ('public', 'private', 'protected') else None

    def visit(cursor, function: str | None) -> None:
        if cursor is None:
            return
        cursor_kind = cursor.kind
        if cursor_kind in macro_kinds:
            return
        if cursor_kind == kind.INCLUSION_DIRECTIVE:
            includer, _ = location(cursor)
            try:
                included = cursor.get_included_file()
            except Exception:  # noqa: BLE001
                included = None
            if includer and included is not None:
                target = _project_rel(included.name, root)
                if target and target != includer:
                    builder.includes.append({
                        'from': includer, 'to': target,
                        'kind': 'include', 'confidence': 'libclang',
                    })
                    builder.files.setdefault(includer, {
                        'path': includer, 'kind': 'source', 'includes': [], 'lines': None,
                    })['includes'].append(target)
                    builder._add_file(target)
            return

        file, line = location(cursor)
        if file is None:
            # System/header-only cursor: skip the whole subtree.
            return

        if cursor_kind == kind.NAMESPACE:
            for child in cursor.get_children():
                visit(child, function)
            return

        if cursor_kind in (kind.LINKAGE_SPEC, kind.UNEXPOSED_DECL):
            for child in cursor.get_children():
                visit(child, function)
            return

        if cursor_kind in record_kinds:
            qualified = _qualified(cursor, cindex)
            if not qualified:
                return
            tag = 'struct' if cursor_kind == kind.STRUCT_DECL else (
                'union' if cursor_kind == kind.UNION_DECL else 'class')
            symbol = {
                'id': f'record:{qualified}',
                'kind': tag,
                'kind_group': 'record',
                'name': cursor.spelling,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'bases': [],
                'fields': [],
                'complete': True,
            }
            builder._add_symbol(symbol)
            for child in cursor.get_children():
                if child.kind == kind.CXX_BASE_SPECIFIER:
                    base_type = child.type.spelling
                    if base_type:
                        symbol['bases'].append({
                            'type': base_type,
                            'access': access(child),
                        })
                        builder.raw_edges.append({
                            'from': symbol['id'], 'target': base_type,
                            'kind': 'inherit', 'confidence': 'libclang',
                        })
                elif child.kind == kind.FIELD_DECL:
                    field_type = child.type.spelling
                    symbol['fields'].append({
                        'name': child.spelling,
                        'type': field_type,
                        'access': access(child),
                    })
                    for token in _type_tokens(field_type):
                        builder.raw_edges.append({
                            'from': symbol['id'], 'target': token,
                            'kind': 'field_type', 'confidence': 'libclang',
                        })
                else:
                    visit(child, function)
            return

        if cursor_kind in function_kinds:
            qualified = _qualified(cursor, cindex)
            if not qualified:
                return
            qual_type = cursor.type.spelling
            arguments = []
            try:
                arguments = list(cursor.get_arguments())
            except Exception:  # noqa: BLE001
                pass
            params = [{
                'name': argument.spelling,
                'type': argument.type.spelling,
            } for argument in arguments]
            symbol_id = f'function:{qualified}'
            if qual_type:
                symbol_id += f'#{qual_type}'
            symbol = {
                'id': symbol_id,
                'kind': ('method' if cursor_kind == kind.CXX_METHOD else
                         'constructor' if cursor_kind == kind.CONSTRUCTOR else
                         'destructor' if cursor_kind == kind.DESTRUCTOR else
                         'function'),
                'kind_group': 'function',
                'name': cursor.spelling,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'type': qual_type,
                'signature': qual_type,
                'params': params,
                'storage_class': None,
                'virtual': False,
                'access': access(cursor),
            }
            builder._add_symbol(symbol)
            for param in params:
                for token in _type_tokens(param.get('type')):
                    builder.raw_edges.append({
                        'from': symbol_id, 'target': token,
                        'kind': 'param_type', 'confidence': 'libclang',
                    })
            for token in _type_tokens(qual_type):
                builder.raw_edges.append({
                    'from': symbol_id, 'target': token,
                    'kind': 'return_type', 'confidence': 'libclang',
                })
            for child in cursor.get_children():
                if child.kind == kind.PARM_DECL:
                    continue
                visit(child, symbol_id)
            return

        if cursor_kind == kind.ENUM_DECL:
            qualified = _qualified(cursor, cindex)
            if not qualified:
                return
            underlying = None
            try:
                underlying = cursor.enum_type.spelling
            except Exception:  # noqa: BLE001
                pass
            constants = [child.spelling for child in cursor.get_children()
                         if child.kind == kind.ENUM_CONSTANT_DECL and child.spelling]
            builder._add_symbol({
                'id': f'enum:{qualified}',
                'kind': 'enum',
                'kind_group': 'enum',
                'name': cursor.spelling,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'underlying': underlying,
                'constants': constants,
            })
            return

        if cursor_kind in (kind.TYPEDEF_DECL, kind.TYPE_ALIAS_DECL):
            qualified = _qualified(cursor, cindex)
            if not qualified:
                return
            underlying = None
            try:
                underlying = cursor.underlying_typedef_type.spelling
            except Exception:  # noqa: BLE001
                pass
            builder._add_symbol({
                'id': f'typedef:{qualified}',
                'kind': 'typedef',
                'kind_group': 'typedef',
                'name': cursor.spelling,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'underlying': underlying,
            })
            return

        if cursor_kind == kind.VAR_DECL:
            try:
                parent_kind = cursor.semantic_parent.kind
            except Exception:  # noqa: BLE001
                parent_kind = None
            if parent_kind not in (kind.TRANSLATION_UNIT, kind.NAMESPACE):
                return
            qualified = _qualified(cursor, cindex)
            if not qualified:
                return
            var_type = cursor.type.spelling
            builder._add_symbol({
                'id': f'variable:{qualified}',
                'kind': 'variable',
                'kind_group': 'variable',
                'name': cursor.spelling,
                'qualified_name': qualified,
                'file': file,
                'line': line,
                'declarations': [{'file': file, 'line': line}],
                'type': var_type,
                'storage_class': None,
            })
            for token in _type_tokens(var_type):
                builder.raw_edges.append({
                    'from': f'variable:{qualified}', 'target': token,
                    'kind': 'variable_type', 'confidence': 'libclang',
                })
            return

        if cursor_kind == kind.CALL_EXPR and function:
            try:
                referenced = cursor.referenced
            except Exception:  # noqa: BLE001
                referenced = None
            if referenced is not None and referenced.kind in function_kinds:
                target = _qualified(referenced, cindex)
                if target:
                    builder.raw_edges.append({
                        'from': function, 'target': target,
                        'kind': 'call', 'confidence': 'libclang',
                    })
            for child in cursor.get_children():
                visit(child, function)
            return

        for child in cursor.get_children():
            visit(child, function)

    for entry in entries:
        relative = _project_rel(str(entry['file']), root) or str(entry['file'])
        try:
            # libclang takes the source file separately; leaving it in args
            # makes some libclang builds treat it as a second input.
            args = [arg for arg in compile_arguments(entry)
                    if arg != str(entry['file'])]
            tu = index.parse(
                str(entry['file']),
                args=args,
                options=options,
            )
        except Exception as exc:  # noqa: BLE001
            translation_units.append({
                'file': relative,
                'status': 'failed',
                'returncode': -1,
                'diagnostics': f'{type(exc).__name__}: {exc}',
            })
            continue
        diagnostics = []
        errors = 0
        for i in range(len(tu.diagnostics)):
            diagnostic = tu.diagnostics[i]
            if diagnostic.severity >= cindex.Diagnostic.Error:
                errors += 1
            diagnostics.append(str(diagnostic))
        before = len(builder.symbols)
        try:
            for child in tu.cursor.get_children():
                visit(child, None)
        except Exception as exc:  # noqa: BLE001 - keep partial results
            diagnostics.append(f'visitor error: {type(exc).__name__}: {exc}')
            errors += 1
        translation_units.append({
            'file': relative,
            'status': 'ok' if errors == 0 else 'partial',
            'returncode': 0,
            'diagnostics': '\n'.join(diagnostics[:8])[:4000],
            'symbols_added': len(builder.symbols) - before,
        })

    if not builder.symbols:
        return None
    model = builder.finish(entries, compile_commands, clang, version, translation_units)
    model['frontend']['backend'] = 'libclang'
    model['limitations'].append(
        'libclang 后端按语义父节点构建限定名；宏生成声明与模板实例的覆盖范围受 libclang 游标限制。'
    )
    return model
