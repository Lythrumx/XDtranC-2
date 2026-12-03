"""Generate a practical ``compile_commands.json`` for small C++ projects.

This is deliberately a *fallback* generator, not a replacement for CMake's
compilation database.  It scans project sources, adds every header directory as
an include path, and writes one clang++ entry per translation unit.  Projects
with generated headers, custom flags, or non-default build systems should pass
an existing database via ``--compile-commands`` instead.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .clang_frontend import find_clang

SOURCE_EXT = {'.cpp', '.cc', '.cxx', '.c++'}
HEADER_EXT = {'.h', '.hh', '.hpp', '.hxx', '.h++'}
EXCLUDED_PARTS = {
    '.git', '.hg', '.svn', '.deepworks', 'node_modules', 'venv', '.venv',
    'build', 'out', 'target', 'dist', 'outputs', 'desktop-runs',
    '__pycache__', '.idea', '.vscode',
}
EXCLUDED_PREFIXES = ('cmake-build-', 'build-', 'out-')


def _is_excluded(path: Path, root: Path) -> bool:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return True
    for part in parts:
        if part in EXCLUDED_PARTS:
            return True
        if any(part.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
            return True
    return False


def find_existing(root: Path) -> Path | None:
    """Find a build-system generated database before falling back to scanning."""
    root = Path(root).resolve()
    candidates = [
        root / 'compile_commands.json',
        root / 'build' / 'compile_commands.json',
        root / 'out' / 'compile_commands.json',
        root / 'cmake-build-debug' / 'compile_commands.json',
        root / 'cmake-build-release' / 'compile_commands.json',
    ]
    try:
        for child in root.iterdir():
            if child.is_dir() and (
                child.name.startswith('cmake-build-')
                or child.name.startswith('build-')
                or child.name.startswith('out-')
            ):
                candidates.append(child / 'compile_commands.json')
    except OSError:
        pass
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def discover_sources(root: Path) -> list[Path]:
    sources: list[Path] = []
    for path in root.rglob('*'):
        if not path.is_file() or path.suffix.lower() not in SOURCE_EXT:
            continue
        if _is_excluded(path, root):
            continue
        sources.append(path.resolve())
    return sorted(sources, key=lambda item: str(item).lower())


def discover_include_dirs(root: Path) -> list[Path]:
    include_dirs = {root}
    for path in root.rglob('*'):
        if not path.is_file() or path.suffix.lower() not in HEADER_EXT:
            continue
        if _is_excluded(path, root):
            continue
        include_dirs.add(path.parent.resolve())
    return sorted(include_dirs, key=lambda item: (len(item.parts), str(item).lower()))


def build_entries(
    root: str | Path,
    *,
    clang: str | None = None,
    include_dirs: list[str] | None = None,
    defines: list[str] | None = None,
    std: str = 'c++17',
) -> dict:
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f'project root is not a directory: {root}')
    compiler = find_clang(clang)
    if compiler is None:
        raise ValueError('clang++ not found; set --clang or install LLVM')
    sources = discover_sources(root)
    if not sources:
        raise ValueError(f'no C++ sources found under {root}')

    includes = list(discover_include_dirs(root))
    for extra in include_dirs or []:
        path = Path(extra)
        if not path.is_absolute():
            path = root / path
        if path.is_dir():
            includes.append(path.resolve())
    # Preserve order while removing duplicates.
    seen: set[str] = set()
    unique_includes: list[Path] = []
    for path in includes:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique_includes.append(path)

    include_args = [f'-I{path}' for path in unique_includes]
    define_args = [f'-D{value}' for value in (defines or [])]
    entries = []
    for source in sources:
        entries.append({
            'directory': str(root),
            'file': str(source),
            'arguments': [str(compiler), f'-std={std}', *include_args, *define_args, '-c', str(source)],
        })
    return {
        'root': str(root),
        'compiler': str(compiler),
        'sources': len(sources),
        'include_dirs': [str(path) for path in unique_includes],
        'entries': entries,
    }


def write_database(result: dict, output: str | Path) -> Path:
    path = Path(output)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result['entries'], ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )
    return path.resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description='Generate compile_commands.json for a small C++ project')
    parser.add_argument('root')
    parser.add_argument('--output', default=None, help='database path; defaults to <root>/compile_commands.json')
    parser.add_argument('--reuse-existing', action='store_true', help='use a database already present in the project')
    parser.add_argument('--clang', default=None)
    parser.add_argument('--include', action='append', default=[], help='extra include directory (repeatable)')
    parser.add_argument('--define', action='append', default=[], help='extra preprocessor definition (repeatable)')
    parser.add_argument('--std', default='c++17')
    args = parser.parse_args()

    try:
        existing = find_existing(Path(args.root)) if args.reuse_existing else None
        if existing:
            print(json.dumps({
                'ok': True,
                'path': str(existing),
                'existing': True,
                'sources': None,
                'compiler': None,
                'include_dirs': [],
            }, ensure_ascii=False, indent=2))
            return 0

        result = build_entries(
            args.root,
            clang=args.clang,
            include_dirs=args.include,
            defines=args.define,
            std=args.std,
        )
        output = args.output or str(Path(args.root).resolve() / 'compile_commands.json')
        path = write_database(result, output)
    except (OSError, ValueError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({
        'ok': True,
        'path': str(path),
        'existing': False,
        'sources': result['sources'],
        'compiler': result['compiler'],
        'include_dirs': result['include_dirs'],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
