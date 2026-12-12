import json
import tempfile
import unittest
from pathlib import Path

from xdtranc.validation.library import check_library


class LibraryGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ('ok', 'pending', 'wrong-policy'):
            (self.root / 'real-projects' / name).mkdir(parents=True)
        self.config = {
            'schema_version': 1,
            'enforced': True,
            'allowed_source_roots': ['real-projects/ok', 'real-projects/pending', 'real-projects/wrong-policy'],
            'exempt_roots': ['outputs'],
            'approved_libraries': [
                {'id': 'ok', 'path': 'real-projects/ok', 'approval_id': 'APPROVED-1',
                 'provider_policy': 'approved-endpoint-only'},
                {'id': 'pending', 'path': 'real-projects/pending', 'approval_id': 'PENDING',
                 'provider_policy': 'approved-endpoint-only'},
                {'id': 'wrong-policy', 'path': 'real-projects/wrong-policy', 'approval_id': 'APPROVED-2',
                 'provider_policy': 'external-ok'},
            ],
            'audit_log': 'outputs/audit/source-upload.jsonl',
        }
        self.config_path = self.root / 'compliance.json'
        self.config_path.write_text(json.dumps(self.config), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, library_id):
        return check_library(library_id, root=self.root, config_path=self.config_path)

    def test_approved_library_allowed(self):
        decision = self.check('ok')
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.library_id, 'ok')

    def test_pending_library_denied(self):
        decision = self.check('pending')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'approval_pending')

    def test_unknown_library_denied(self):
        decision = self.check('unknown')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'library_not_registered')

    def test_provider_policy_denied(self):
        decision = self.check('wrong-policy')
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'provider_policy_denied')

    def test_missing_config_fails_closed(self):
        from xdtranc.validation.compliance import ComplianceError
        with self.assertRaises(ComplianceError):
            check_library('ok', root=self.root, config_path=self.root / 'missing.json')


if __name__ == '__main__':
    unittest.main()
