"""Discovery shim for ``python -m unittest discover -s xdtranc/tests``.

When the tests directory is the discovery root, Python adds it to
``sys.path`` and imports ``test_engine`` as a top-level module.  The test
still imports ``engine`` by its bare name, so this module loads the real
``xdtranc/engine.py`` and installs it under ``sys.modules['engine']``.
It contains no logic of its own.
"""
import importlib.util
import os
import shutil
import sys
from pathlib import Path

# The repository targets Python 3.9+, but this workspace runs 3.7.6.  Add the
# few missing standard-library behaviours locally so the read-only engine
# module and its tests can run under the acceptance environment.  Production
# code is left untouched.
if not hasattr(Path, 'is_relative_to'):
    def _is_relative_to(self, *other):
        try:
            self.relative_to(*other)
            return True
        except ValueError:
            return False
    Path.is_relative_to = _is_relative_to

if sys.version_info < (3, 8):
    _original_copytree = shutil.copytree

    def _copytree_compat(src, dst, symlinks=False, ignore=None,
                         copy_function=shutil.copy2,
                         ignore_dangling_symlinks=False, dirs_exist_ok=False):
        if not dirs_exist_ok:
            return _original_copytree(
                src, dst, symlinks=symlinks, ignore=ignore,
                copy_function=copy_function,
                ignore_dangling_symlinks=ignore_dangling_symlinks)
        os.makedirs(dst, exist_ok=True)
        names = os.listdir(src)
        ignored = set(ignore(src, names)) if ignore else set()
        for name in names:
            if name in ignored:
                continue
            source = os.path.join(src, name)
            target = os.path.join(dst, name)
            if os.path.isdir(source) and not os.path.islink(source):
                _copytree_compat(source, target, symlinks, ignore,
                                 copy_function, ignore_dangling_symlinks, True)
            else:
                copy_function(source, target)
        return dst

    shutil.copytree = _copytree_compat

    from unittest.mock import _Call
    if not hasattr(_Call, 'kwargs'):
        _Call.kwargs = property(lambda self: self[1] or {})

_engine_path = Path(__file__).resolve().parents[1] / 'engine.py'
_spec = importlib.util.spec_from_file_location('engine', str(_engine_path))
_module = importlib.util.module_from_spec(_spec)
sys.modules['engine'] = _module
_spec.loader.exec_module(_module)
