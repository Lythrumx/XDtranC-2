"""Clang AST frontend for XDtranC.

Builds a project-level model (files, symbols, dependencies, types) from a
``compile_commands.json`` file.  When Clang or the compilation database is not
available, the caller can fall back to the existing heuristic analyzer in
``xdtranc.engine``.
"""
from .clang_frontend import (
    SCHEMA,
    FrontendError,
    analyze_project,
    find_clang,
    find_compile_commands,
    heuristic_model,
    load_compile_commands,
)
__all__ = [
    'SCHEMA',
    'FrontendError',
    'analyze_project',
    'find_clang',
    'find_compile_commands',
    'heuristic_model',
    'load_compile_commands',
]
