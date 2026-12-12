"""Unit tests for the source-upload compliance gate and audit trail."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from xdtranc.validation.audit import append_event, read_events
from xdtranc.validation.compliance import (
    ComplianceError,
    check_source,
    is_inside,
    load_config,
    scan_denied,
)


class ComplianceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / 'desktop' / 'config').mkdir(parents=True)
        for lib in ('tinyxml2', 'caravan', 'trojan'):
            (self.root / 'real-projects' / lib / 'src').mkdir(parents=True)
            (self.root / 'real-projects' / lib / 'src' / 'main.cpp').write_text(
                'int main(){return 0;}', encoding='utf-8'
            )
        (self.root / 'outputs' / 'real-convert' / 'demo').mkdir(parents=True)
        (self.root / 'outputs' / 'real-convert' / 'demo' / 'report.json').write_text(
            '{}', encoding='utf-8'
        )
        self.config_path = self.root / 'desktop' / 'config' / 'compliance.json'
        self.write_config()

    def tearDown(self):
        self._tmp.cleanup()

    def write_config(self, **overrides):
        config = {
            'schema_version': 1,
            'enforced': True,
            'allowed_source_roots': ['real-projects/tinyxml2', 'real-projects/caravan'],
            'exempt_roots': ['outputs'],
            'approved_libraries': [
                {
                    'id': 'tinyxml2',
                    'path': 'real-projects/tinyxml2',
                    'approval_id': 'APR-001',
                    'approved_by': 'committee',
                    'approved_at': '2026-12-01',
                    'provider_policy': 'approved-endpoint-only',
                },
                {
                    'id': 'caravan',
                    'path': 'real-projects/caravan',
                    'approval_id': 'PENDING',
                    'approved_by': '',
                    'approved_at': '',
                    'provider_policy': 'approved-endpoint-only',
                },
            ],
            'deny_globs': ['**/.env', '**/*.pem'],
            'audit_log': 'outputs/audit/source-upload.jsonl',
        }
        config.update(overrides)
        self.config_path.write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')
        return config

    def check(self, path, **kwargs):
        return check_source(path, root=self.root, config_path=self.config_path, **kwargs)

    def test_approved_library_allowed(self):
        decision = self.check('real-projects/tinyxml2')
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, 'approved')
        self.assertEqual(decision.library_id, 'tinyxml2')
        self.assertEqual(decision.approval_id, 'APR-001')
        self.assertEqual(decision.source_root, 'real-projects/tinyxml2')

    def test_pending_approval_denied(self):
        decision = self.check('real-projects/caravan')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'approval_pending')
        self.assertEqual(decision.library_id, 'caravan')

    def test_unregistered_root_denied(self):
        decision = self.check('real-projects/trojan')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'source_root_not_allowed')

    def test_traversal_into_unregistered_sibling_denied(self):
        decision = self.check('real-projects/tinyxml2/../trojan')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'source_root_not_allowed')

    def test_sibling_prefix_is_not_inside(self):
        outside = self.root / 'real-projects' / 'tinyxml2-extra'
        self.assertFalse(is_inside(outside, self.root / 'real-projects' / 'tinyxml2'))

    def test_exempt_artifact_allowed(self):
        decision = self.check('outputs/real-convert/demo')
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, 'exempt_artifact')
        self.assertEqual(decision.exempt, 'outputs')

    def test_deny_glob_blocks_upload(self):
        (self.root / 'real-projects' / 'tinyxml2' / 'src' / '.env').write_text(
            'SECRET=1', encoding='utf-8'
        )
        decision = self.check('real-projects/tinyxml2')
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.reason.startswith('denied_pattern:'))

    def test_scan_denied_ignores_clean_tree(self):
        self.assertIsNone(scan_denied(self.root / 'real-projects' / 'tinyxml2', ['**/.env']))

    def test_missing_config_fails_closed(self):
        self.config_path.unlink()
        with self.assertRaises(ComplianceError):
            load_config(self.config_path, self.root)

    def test_missing_source_denied(self):
        decision = self.check('real-projects/does-not-exist')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'source_missing')

    def test_not_enforced_still_audits(self):
        self.write_config(enforced=False)
        decision = self.check('real-projects/trojan', audit=True)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, 'not_enforced')
        events = read_events(self.root / 'outputs' / 'audit' / 'source-upload.jsonl')
        self.assertEqual(events[-1]['event'], 'upload_allowed')
        self.assertEqual(events[-1]['reason'], 'not_enforced')

    def test_audit_records_denial_without_absolute_path(self):
        decision = self.check('real-projects/caravan', audit=True)
        self.assertFalse(decision.allowed)
        path = self.root / 'outputs' / 'audit' / 'source-upload.jsonl'
        events = read_events(path)
        self.assertEqual(len(events), 1)
        record = events[0]
        self.assertEqual(record['event'], 'upload_denied')
        self.assertEqual(record['reason'], 'approval_pending')
        self.assertEqual(record['source_root'], 'real-projects/caravan')
        self.assertNotIn(str(self.root), record['source_root'])
        self.assertEqual(record['result'], 'denied')
        self.assertEqual(
            set(record),
            {
                'ts', 'event', 'library_id', 'source_root', 'chunk_count',
                'config_sha256', 'provider', 'approval_id', 'result', 'reason',
            },
        )

    def test_audit_drops_unknown_fields_and_absolute_paths(self):
        target = self.root / 'outputs' / 'audit' / 'manual.jsonl'
        record = append_event(
            target,
            'upload_allowed',
            source_root='C:\\Users\\someone\\secret\\lib',
            library_id='tinyxml2',
            chunk_count='7',
            reason='line1\nline2',
            source_text='int main() {}',
            api_key='sk-should-not-be-written',
        )
        self.assertEqual(record['source_root'], 'lib')
        self.assertEqual(record['chunk_count'], 7)
        self.assertEqual(record['reason'], 'line1 line2')
        self.assertNotIn('source_text', record)
        self.assertNotIn('api_key', record)
        self.assertNotIn('sk-should-not-be-written', target.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
