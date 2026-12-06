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
        self.receipt['findings']['x'] = {'repo': self.repo, 'scope': self.scope, 'id': 'GHSA-TEST', 'version': '16.4.6'}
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

    def test_missing_or_invalid_findings(self):
        for value in (None, [], 'clean'):
            with self.subTest(value=value):
                self.receipt['findings'] = value
                self.assertIn('missing or invalid findings object', self.check())
        del self.receipt['findings']
        self.assertIn('missing or invalid findings object', self.check())

    def test_malformed_finding_identity(self):
        valid = {'repo': self.repo, 'scope': self.scope, 'id': 'GHSA-TEST', 'version': '16.4.6'}
        for field in valid:
            with self.subTest(field=field):
                self.receipt['findings'] = {'x': {k: v for k, v in valid.items() if k != field}}
                self.assertIn('invalid advisory finding identity', self.check())
        self.receipt['findings'] = {'x': None}
        self.assertIn('invalid advisory finding identity', self.check())

    def test_resolution_url_matches_exact_path(self):
        item = self.receipt['inventory'][0]['resolved'][0]
        prefix = f'https://github.com/{self.repo}/blob/{self.head}/'
        for suffix in ('', 'unrelated.txt', 'bun.lock?raw=1', 'bun.lock#L1'):
            with self.subTest(suffix=suffix):
                item['url'] = prefix + suffix
                self.assertIn('invalid commit-bound resolution evidence', self.check())
        item['path'] = 'packages/my app/#lock.json'
        item['url'] = prefix + 'packages/my%20app/%23lock.json'
        self.assertEqual(self.check(), [])
        for path in ('', '/bun.lock', '../bun.lock', 'x/../bun.lock', 'x//bun.lock', 'x\\bun.lock'):
            with self.subTest(path=path):
                item['path'] = path
                item['url'] = prefix + path
                self.assertIn('invalid commit-bound resolution evidence', self.check())

    def test_no_next_is_not_pass(self):
        self.receipt['inventory'][0]['resolved'] = []
        self.assertTrue(self.check())


if __name__ == '__main__':
    unittest.main()
