# Next.js security evidence and remediation

Status: candidate; authority effect: none. Related queue: #77.

A committed dependency resolution, an advisory version match, a feature-specific exposure assessment, an accepted source commit, and an actual deployed artifact are distinct evidence classes. A monitoring result cannot authorize remediation. A remediation candidate cannot authorize merge or deployment.

## Read-only collection contract

Use the official Next.js maintainer advisory index/API and GitHub reviewed global advisory API, official Next.js and Vercel security announcements, tagged releases, and npm exact-version package metadata. Follow pagination; compare ranges and corrections from both sources; record disagreements rather than suppressing them. Discover default-branch and workspace manifests, exact text and binary lockfile resolutions where supported, direct/transitive dependencies and open PR heads. Bind each observation to repository, scope, branch, commit, path, blob and official source. Unsupported formats, inaccessible repositories, failed source fetches and truncated trees are coverage gaps, not clean scans. Deployment is separate: record actual artifact-resolved dependency versions, source SHA and alias/preview context. Source hints alone never prove exploitability.

Persistent receipts are private operator-controlled JSON. Version 1 includes observed_at (timezone-aware ISO timestamp), authority_effect (none), sources (URL and retrieved record counts), inventory (repository/scope/commit/gaps/resolved entries with path/version/blob/URL), findings (GHSA/repo/version/scope, official affected ranges, fix and evidence), coverage (unresolved collection failures), alerts and deployment_status. Keep timestamped receipts; deduplicate by advisory/repository/resolved version and material scope/changes. A missing observation in an incomplete run cannot clear a previous finding. Never publish private inventory in this public repository.

## Local evidence-only validator

Run against a trusted collector receipt:

    python scripts/validate_next_security_receipt.py /secure/receipt.json --repository Quirk-Systems/example --scope pr:123 --head EXPECTED_40_HEX_SHA

Use an independently verified full candidate SHA. Exit 1 is HOLD; exit 0 is EVIDENCE_ONLY. Receipt freshness is limited to 24 hours. The validator rejects incomplete coverage, absent advisory feeds, unresolved findings on that candidate, missing/duplicate exact-head inventory and missing or invalid resolution evidence. It does not independently fetch sources, authenticate the receipt, recompute ranges, prove deployment, prove a build, enforce a ruleset or authorize merge. It trusts a separately authenticated collector and requires independent review of the actual evidence. A forged receipt is not proof. A no-Next candidate requires a separate inventory review, not a validator pass. Existing evidence-binding, exact-base and governed decision controls still apply.

## Remediation contract

1. Recheck official source ranges and supported release lines immediately before implementing and before admitting a candidate.
2. Preserve the current corrected default branch when reconciling older PRs. Choose the smallest supported compatible correction that addresses the full applicable advisory set; an old first fix may itself be vulnerable.
3. Regenerate locks using the declared package manager in an isolated checkout. Inspect Next, React/React DOM, ESLint, Sharp, SWC, engines, workspace and transitive changes. Never fabricate integrity metadata.
4. Run frozen installation, build, lint, tests, dependency audit and relevant isolated E2E; record exact commands, exit codes, lock digest and head. Do not suppress failures or claim skipped checks passed. Avoid production credentials and paid operations.
5. Require the existing two-commit evidence protocol and a separate human decision for merge and deployment. Recheck base drift and deployed artifact/rollback evidence. Do not enable auto-merge or mutate deployment settings through the monitor.

Official sources: https://github.com/vercel/next.js/security/advisories ; https://nextjs.org/blog/november-2026-security-release ; https://nextjs.org/blog/upcoming-nextjs-security-release-december-2026 ; https://nextjs.org/support-policy ; https://registry.npmjs.org/next/latest . As of 2026-12-05 the December release is announced for December 15; do not label 16.5.0 as the forthcoming security fix. Historical version numbers are not perpetual security floors.

This candidate adds a structural validator, not the live collector or an activated CI gate. Full organization validation and commit-bound evidence receipt are outstanding before admission. No authority expansion.
