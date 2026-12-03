"""Tests for B3 source/library gates and the audit whitelist."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from xdtranc.validation import audit, compliance


class ComplianceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'repo'
        self.tiny = self.root / 'real-projects' / 'tinyxml2'
        self.caravan = self.root / 'real-projects' / 'caravan'
        self.demo = self.root / 'xdtranc' / 'frontend' / 'examples' / 'demo'
        for directory in (self.tiny / 'src', self.caravan / 'src', self.demo):
            directory.mkdir(parents=True)
            (directory / 'main.cpp').write_text('int main() { return 0; }\n', encoding='utf-8')
        (self.tiny / '.env').write_text('SECRET=do-not-log\n', encoding='utf-8')
        (self.tiny / 'id_rsa').write_text('private\n', encoding='utf-8')

        self.config_path = self.root / 'compliance.json'
        self._write_config()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_config(self, *, version: int = 1, caravan_approval: str = 'PENDING') -> None:
        self.config_path.write_text(
            json.dumps(
                {
                    'schema_version': version,
                    'allowed_source_roots': [
                        'xdtranc/frontend/examples/demo',
                        'real-projects/tinyxml2',
                    ],
                    'approved_libraries': [
                        {
                            'id': 'tinyxml2',
                            'path': 'real-projects/tinyxml2',
                            'approval_id': 'PENDING',
                        },
                        {
                            'id': 'caravan',
                            'path': 'real-projects/caravan',
                            'approval_id': caravan_approval,
                        },
                    ],
                    'deny_globs': ['**/.env', '**/*.pem', '**/*.key', '**/id_rsa*'],
                    'redaction': {'enabled': True, 'strip_source_snippets': True},
                    'audit_log': 'outputs/audit/source-upload.jsonl',
                },
                ensure_ascii=False,
            ),
            encoding='utf-8',
        )

    def test_allowed_library_source(self) -> None:
        config = compliance.load_config(self.config_path)
        decision = compliance.check_source(str(self.tiny / 'src'), config, str(self.root))
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.library_id, 'tinyxml2')
        self.assertEqual(decision.source_root, 'real-projects/tinyxml2')

    def test_unapproved_root_is_denied(self) -> None:
        config = compliance.load_config(self.config_path)
        decision = compliance.check_source(str(self.caravan / 'src'), config, str(self.root))
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'source_root_not_approved')

    def test_outside_workspace_is_denied(self) -> None:
        config = compliance.load_config(self.config_path)
        decision = compliance.check_source(str(Path(self.temp.name) / 'outside'), config, str(self.root))
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'source_outside_workspace')

    def test_deny_globs(self) -> None:
        config = compliance.load_config(self.config_path)
        env = compliance.check_source(str(self.tiny / '.env'), config, str(self.root))
        key = compliance.check_source(str(self.tiny / 'id_rsa'), config, str(self.root))
        self.assertEqual(env.reason, 'source_path_denied')
        self.assertEqual(key.reason, 'source_path_denied')

    def test_synthetic_demo_is_allowed(self) -> None:
        config = compliance.load_config(self.config_path)
        decision = compliance.check_source(str(self.demo), config, str(self.root))
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.library_id, 'synthetic')

    def test_library_pending_is_denied(self) -> None:
        config = compliance.load_config(self.config_path)
        allowed, reason = compliance.check_library('tinyxml2', config)
        self.assertFalse(allowed)
        self.assertEqual(reason, 'library_approval_pending')
        allowed, reason = compliance.check_library('missing', config)
        self.assertFalse(allowed)
        self.assertEqual(reason, 'library_not_approved')

    def test_library_with_approval_is_allowed(self) -> None:
        self._write_config(caravan_approval='APPROVED-2026-001')
        config = compliance.load_config(self.config_path)
        allowed, reason = compliance.check_library('caravan', config)
        self.assertTrue(allowed)
        self.assertEqual(reason, 'ok')

    def test_audit_whitelist_and_redaction(self) -> None:
        path = self.root / 'outputs' / 'audit' / 'source-upload.jsonl'
        record = audit.append_event(
            str(path),
            'upload_denied',
            library_id='tinyxml2',
            source_root='real-projects/tinyxml2',
            chunk_count=2,
            config_sha256='abc123',
            provider='unit-test',
            approval_id='PENDING',
            result='denied',
            reason='source_path_denied',
            source_code='SECRET=do-not-log',
            api_key='should-be-dropped',
        )
        self.assertEqual(tuple(record.keys()), audit.AUDIT_FIELDS)
        self.assertNotIn('source_code', record)
        self.assertNotIn('api_key', record)
        text = path.read_text(encoding='utf-8')
        self.assertNotIn('SECRET', text)
        self.assertEqual(len(text.strip().splitlines()), 1)

    def test_audit_blanks_absolute_source_root(self) -> None:
        path = self.root / 'outputs' / 'audit' / 'source-upload.jsonl'
        record = audit.append_event(
            str(path),
            'upload_allowed',
            library_id='tinyxml2',
            source_root='C:\\secret\\tinyxml2',
            result='allowed',
            reason='entry_gate',
        )
        self.assertEqual(record['source_root'], '')
        self.assertNotIn('C:\\secret', path.read_text(encoding='utf-8'))

    def test_audit_rejects_invalid_reason_code(self) -> None:
        path = self.root / 'outputs' / 'audit' / 'source-upload.jsonl'
        record = audit.append_event(str(path), 'upload_denied', reason='source code: int main()')
        self.assertEqual(record['reason'], 'invalid_reason')

    def test_rejects_unknown_schema_version(self) -> None:
        self._write_config(version=2)
        with self.assertRaises(ValueError):
            compliance.load_config(self.config_path)

    def test_missing_config_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            compliance.load_config(self.root / 'missing.json')


if __name__ == '__main__':
    unittest.main()
