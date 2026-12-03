"""Tests for the Clang AST frontend.

Run with:
    python -m unittest discover -s xdtranc/frontend/tests -v
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from xdtranc.frontend import FrontendError, analyze_project, find_clang
from xdtranc.frontend.clang_frontend import _split_command
from xdtranc.frontend.compile_db import build_entries, find_existing, write_database


class FrontendTests(unittest.TestCase):
    def test_windows_command_line_split(self):
        if os.name != 'nt':
            self.skipTest('Windows command line parser only')
        parts = _split_command(
            'clang++ -I"C:/a b/include" -o "C:/a b/out.obj" -c main.cpp')
        self.assertIn('-IC:/a b/include', parts)
        self.assertIn('C:/a b/out.obj', parts)

    def test_missing_database_falls_back(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'main.cpp').write_text('int main() { return 0; }\n', encoding='utf-8')
            model = analyze_project(root, fallback='heuristic')
            self.assertTrue(model['frontend']['fallback'])
            self.assertEqual(model['frontend']['name'], 'heuristic')
            self.assertIn('compile_commands.json not found', model['frontend']['reason'])
            self.assertTrue(any(f['path'] == 'main.cpp' for f in model['files']))

    def test_missing_database_can_error(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'main.cpp').write_text('int main() { return 0; }\n', encoding='utf-8')
            with self.assertRaises(FrontendError):
                analyze_project(root, fallback='error')

    @unittest.skipUnless(find_clang(), 'clang is not installed')
    def test_json_fallback_without_libclang(self):
        clang = find_clang()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / 'main.cpp'
            source.write_text(
                'struct Point { int x; int y; };\n'
                'int add(int a, int b) { return a + b; }\n'
                'int main() { return add(1, 2); }\n',
                encoding='utf-8',
            )
            database = root / 'compile_commands.json'
            database.write_text(json.dumps([{
                'directory': str(root),
                'file': str(source),
                'arguments': [str(clang), '-std=c++17', '-c', str(source), '-o', 'main.o'],
            }]), encoding='utf-8')
            with mock.patch.dict(sys.modules, {'clang': None}):
                model = analyze_project(root, compile_commands=str(database), fallback='error')
            self.assertEqual(model['frontend'].get('backend'), 'json-ast')
            self.assertTrue(any(symbol['qualified_name'] == 'main' for symbol in model['symbols']))
            self.assertTrue(any(edge['kind'] == 'call' for edge in model['dependencies']))

    def test_find_existing_compile_database(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            build = root / 'build'
            build.mkdir()
            database = build / 'compile_commands.json'
            database.write_text('[]\n', encoding='utf-8')
            self.assertEqual(find_existing(root), database.resolve())
            self.assertIsNone(find_existing(root / 'missing'))

    @unittest.skipUnless(find_clang(), 'clang is not installed')
    def test_generate_compile_database(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'include').mkdir()
            (root / 'src').mkdir()
            header = root / 'include' / 'value.h'
            header.write_text('int value();\n', encoding='utf-8')
            source = root / 'src' / 'main.cpp'
            source.write_text(
                '#include "value.h"\nint main() { return value(); }\n',
                encoding='utf-8',
            )

            result = build_entries(root)
            self.assertEqual(result['sources'], 1)
            self.assertIn(str(root / 'include'), result['include_dirs'])
            self.assertEqual(result['entries'][0]['file'], str(source))
            self.assertIn('-I' + str(root / 'include'), result['entries'][0]['arguments'])

            database = write_database(result, root / 'generated' / 'compile_commands.json')
            loaded = json.loads(database.read_text(encoding='utf-8'))
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]['file'], str(source))

    @unittest.skipUnless(find_clang(), 'clang is not installed')
    def test_clang_end_to_end(self):
        clang = find_clang()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / 'main.cpp'
            source.write_text(
                '#include <string>\n'
                'class Greeter {\n'
                'public:\n'
                '  std::string name;\n'
                '  Greeter(std::string n) : name(n) {}\n'
                '  std::string greet() const { return "hi " + name; }\n'
                '};\n'
                'int add(int a, int b) { return a + b; }\n'
                'int main() { Greeter g("x"); return add(1, 2) + (int)g.greet().size(); }\n',
                encoding='utf-8',
            )
            database = root / 'compile_commands.json'
            database.write_text(json.dumps([{
                'directory': str(root),
                'file': str(source),
                'arguments': [str(clang), '-std=c++17', '-c', str(source), '-o', 'main.o'],
            }]), encoding='utf-8')

            model = analyze_project(root, compile_commands=str(database), fallback='error')
            self.assertEqual(model['frontend']['name'], 'clang')
            self.assertFalse(model['frontend']['fallback'])
            self.assertGreaterEqual(model['stats']['translation_units'], 1)

            names = {symbol['qualified_name'] for symbol in model['symbols']}
            self.assertIn('Greeter', names)
            self.assertIn('add', names)
            self.assertIn('main', names)
            self.assertIn('Greeter::greet', names)

            calls = [edge for edge in model['dependencies'] if edge['kind'] == 'call']
            self.assertTrue(any(edge['to'].startswith('function:add') for edge in calls))
            greeter = next(symbol for symbol in model['symbols']
                           if symbol['qualified_name'] == 'Greeter')
            self.assertTrue(any(field['name'] == 'name' for field in greeter['fields']))


if __name__ == '__main__':
    unittest.main()
