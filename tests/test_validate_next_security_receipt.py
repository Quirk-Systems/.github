import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from validate_next_security_receipt import violations


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 5, tzinfo=dt.timezone.utc)
        self.repo, self.scope, self.head = 'Quirk-Systems/demo', 'pr:1', 'a' * 40
        self.receipt = {'schema': 1, 'authority_effect': 'none', 'observed_at': self.now.isoformat(),
                        'coverage': [], 'findings': {}, 'sources': [
                            {'url': 'https://api.github.com/repos/vercel/next.js/security-advisories?state=published', 'records': 2},
                            {'url': 'https://api.github.com/advisories?ecosystem=npm', 'records': 2}],
                        'inventory': [{'repo': self.repo, 'scope': self.scope, 'commit': self.head,
                                       'gaps': [], 'resolved': [{'path': 'bun.lock', 'version': '16.4.6',
                                       'blob': 'b' * 40, 'url': f'https://github.com/{self.repo}/blob/{self.head}/bun.lock'}]}]}

    def check(self):
        return violations(self.receipt, self.repo, self.scope, self.head, self.now)

    def test_evidence_only(self):
        self.assertEqual(self.check(), [])

    def test_old_head(self):
        self.receipt['inventory'][0]['commit'] = 'c' * 40
        self.assertTrue(self.check())

    def test_missing_source(self):
        self.receipt['sources'].pop()
        self.assertTrue(self.check())

    def test_incomplete(self):
        self.receipt['coverage'] = ['rate-limit']
        self.assertTrue(self.check())

    def test_vulnerable_candidate(self):
        self.receipt['findings']['x'] = {'repo': self.repo, 'scope': self.scope, 'id': 'GHSA-TEST'}
        self.assertIn('unresolved advisory: GHSA-TEST', self.check())

    def test_stale(self):
        self.receipt['observed_at'] = (self.now - dt.timedelta(days=2)).isoformat()
        self.assertTrue(self.check())

    def test_authority(self):
        self.receipt['authority_effect'] = 'merge'
        self.assertTrue(self.check())

    def test_unbound_resolution(self):
        self.receipt['inventory'][0]['resolved'][0]['url'] = 'https://github.com/other/main/bun.lock'
        self.assertTrue(self.check())

    def test_no_next_is_not_pass(self):
        self.receipt['inventory'][0]['resolved'] = []
        self.assertTrue(self.check())


if __name__ == '__main__':
    unittest.main()
