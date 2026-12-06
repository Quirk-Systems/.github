#!/usr/bin/env python3
"""Validate a scanner receipt for an exact candidate; never grant merge/deploy authority."""
import argparse
import datetime as dt
import json
import re
from pathlib import Path


def violations(receipt, repository, scope, head, now, max_age_hours=24):
    errors = []
    if receipt.get('schema') != 1 or receipt.get('authority_effect') != 'none':
        errors.append('invalid schema or authority effect')
    if not re.fullmatch(r'[0-9a-f]{40}', head):
        errors.append('expected exact 40-character head SHA')
    try:
        observed = dt.datetime.fromisoformat(receipt['observed_at'])
        age = (now - observed).total_seconds() / 3600
        if not 0 <= age <= max_age_hours:
            errors.append('stale or future receipt')
    except (KeyError, TypeError, ValueError):
        errors.append('invalid observation timestamp')
    if receipt.get('coverage') != []:
        errors.append('incomplete source or advisory coverage')
    required = ('https://api.github.com/repos/vercel/next.js/security-advisories?',
                'https://api.github.com/advisories?')
    for prefix in required:
        if not any(isinstance(s.get('records'), int) and s['records'] > 0 and
                   s.get('url', '').startswith(prefix) for s in receipt.get('sources', [])):
            errors.append('missing advisory source: ' + prefix)
    candidates = [s for s in receipt.get('inventory', []) if
                  (s.get('repo'), s.get('scope'), s.get('commit')) == (repository, scope, head)]
    if len(candidates) != 1:
        errors.append('missing or duplicate exact-head inventory')
    else:
        scan = candidates[0]
        if scan.get('gaps') != []:
            errors.append('candidate inventory incomplete')
        if not scan.get('resolved'):
            errors.append('no exact Next.js resolution; not a Next.js acceptance receipt')
        for item in scan.get('resolved', []):
            expected = f'https://github.com/{repository}/blob/{head}/'
            if (not re.fullmatch(r'\d+\.\d+\.\d+', item.get('version', '')) or
                not re.fullmatch(r'[0-9a-f]{40}', item.get('blob', '')) or
                not item.get('url', '').startswith(expected) or not item.get('path')):
                errors.append('invalid commit-bound resolution evidence')
    for finding in receipt.get('findings', {}).values():
        if (finding.get('repo'), finding.get('scope')) == (repository, scope):
            errors.append('unresolved advisory: ' + str(finding.get('id')))
    return sorted(set(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--scope', required=True)
    parser.add_argument('--head', required=True)
    args = parser.parse_args()
    try:
        receipt = json.loads(args.receipt.read_text())
        errors = violations(receipt, args.repository, args.scope, args.head, dt.datetime.now(dt.timezone.utc))
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        errors = ['invalid receipt: ' + type(exc).__name__]
    print(json.dumps({'result': 'HOLD' if errors else 'EVIDENCE_ONLY', 'errors': errors,
                      'authority_effect': 'none', 'deployment_verified': False}))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
