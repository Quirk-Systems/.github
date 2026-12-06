# Required-check rollout

Repository files can define checks. They cannot truthfully claim to have changed
owner-only rulesets. Activate enforcement only after the exact check contexts
have run on representative pull requests.

## Content rollout

1. Merge the reviewed `.github` evidence-binding workflow and validator.
2. Record that merge's full 40-character commit SHA.
3. In each caller repository, add a pull-request workflow that calls
   `Quirk-Systems/.github/.github/workflows/reusable-evidence-binding.yml` at
   that full SHA. A branch, tag, short SHA, or placeholder is not acceptable.
4. Do not add a `with:` block or pass repository, range, commands, or secrets.
   The caller supplies only the full-SHA `uses:` reference and read-only contents
   permission. The called workflow fails outside `pull_request` and derives the
   repository, base SHA, and head SHA from the immutable event context.
5. Add a verified two-commit receipt that covers the caller change.

The reusable workflow checks out the caller's explicit head with full history
and checks out its own policy source from `job.workflow_repository` at
`job.workflow_sha`. Both official actions are pinned to complete commit SHAs,
and checkout credentials are not persisted. There are no path filters, so a
later documentation-only or receipt-adjacent change cannot silently skip the
check. Coverage also checks path freshness: modifying an already-receipted path
after its subject fails until a newer qualifying receipt covers that latest
change.

## Choose the target and check eligibility

Work against the repository's actual default branch. The **repository-level**
[default-branch template](../../templates/rulesets/default-branch.json) uses
`~DEFAULT_BRANCH`, including after a rename. An empty repository can advertise a default
branch name before its first commit creates that ref. Record that name and
the absence of the ref separately. On an eligible repository, the
[rules-for-a-branch API](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch)
can return active rules that would match the name even before the branch exists.

| Repository and plan | Owner action |
| --- | --- |
| Public repository on GitHub Free for organizations | Stage a repository-level branch ruleset. Verify the enforcement modes offered for this repository. |
| Private organization repository showing the Team upgrade warning | Keep a reviewed configuration in Git. PRs, reviews and CI can still run voluntarily. Record the plan limitation and the current branch protection separately. |
| Repository with branch ruleset entitlement | For manual import, start Disabled or use Evaluate if offered. Evaluate records would-be violations; Disabled produces no evaluation. Direct Active creation through the owner-reviewed CLI preview and explicit `--apply` is the exception described below. |
| Inherited rules or classic protection already apply | Compare the effective protections before adding any rule. Keep stronger approval, check, deployment, and bypass restrictions. Apply only the missing protections. |

GitHub publishes plan eligibility and the import procedure in its
[repository ruleset guide](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository).
Organization-wide rulesets have their own entitlement and repository selectors.

## Stage the baseline

Export the current ruleset configuration and record conventional branch
protection before editing. In **Settings → Rules → Rulesets → New ruleset**,
choose **Import a ruleset** and select the JSON template. Check the target,
rules, bypasses and enforcement status in the form before saving. On an
existing policy, use the template as a comparison. Repeated imports can
create overlapping rulesets.

The template blocks deletion and force pushes, requires a PR, and requires
resolution of review threads. Its bypass list is empty. Zero required
approvals lets a single-maintainer repository use PRs. Retain existing human
approval requirements. Add one independent approval and stale-review
dismissal on sensitive code when an independent reviewer is available.
Enforce repository-specific ownership through maintained CODEOWNERS entries
and the corresponding review rule. The baseline permits all merge methods
enabled in the repository and leaves normal feature branch creation open.

Add other gates where a working implementation exists. Deployment rules
need an environment that runs before the merge. Signed commits need a tested
path for each contributor and automation. Linear history needs a supported
merge method and an audit of consumers that bind evidence to exact commits.
Confirm that any code scanning, secret protection, quality, or coverage
integration runs on the target PRs and supports the selected thresholds.
Coverage thresholds need a required check for the coverage upload. AI review
availability depends on seats and settings. Keep optional AI reviews advisory.

The owner can activate this baseline on an eligible repository after reviewing
existing protections and the PR path. A flaky or missing check holds up that
specific check requirement. Deletion, force-push and PR protections can
proceed independently. Read the active rules back after each change.

### Apply from an owner's shell

With an authenticated GitHub CLI, preview one public original repository by
name. The helper is scoped to Quirk-Systems. Read access suffices for much
of the inventory. Applying requires repository Administration write access
and a credential that can read back the rule and its bypass list.

```sh
python3 scripts/rollout_branch_baseline.py quirk-os
```

The preferred manual route stages a Disabled or Evaluate rule. An owner who
has reviewed an eligible preview and accepts direct activation may explicitly
choose `python3 scripts/rollout_branch_baseline.py quirk-os --apply` to create
an **Active** rule instead. The helper rechecks the default branch, observed
head, classic protection and effective rules before creation, and rechecks the
target after verification. If a prerequisite changes, stop and review again.

GitHub does not offer atomic conditional creation here: a target can still
change between the last check and the POST. Save the JSON result with the
rollout record. If creation or readback is interrupted, or the helper reports
`created-readback-incomplete`, inspect the created ID and the actual target.
The owner must disable that new standalone rule if it was applied to the wrong
branch or conflicts with prior protection, verify the effective rules, and
record the correction. Never automatically retry or remove pre-existing rules.

## Require a check that actually runs

1. Inventory repository and inherited rulesets, classic protection, and the
   existing functional CI. Record the repository, visibility, default branch,
   plan result, and prior configuration. An inaccessible endpoint leaves the
   setting unknown.
2. On a representative PR, record the head SHA, workflow run URL, exact
   check-run name, and source app. Inspect triggers for docs-only changes,
   forks if accepted, and merge groups if a queue is enabled. A job skipped
   by a condition can report success. Require a job that actually performs
   the intended check on the changes in scope. If different jobs share its
   name and source app, give them distinct names before selecting it.
3. Bind the status check to its observed source app where GitHub offers
   that choice. Keep functional CI alongside the evidence check. In this
   repository the evidence job has emitted `validate`. See the historical
   [owner activation inputs](./OWNER_ACTIVATION_INPUTS.md) and recheck the
   actual PR before using any of those names.
4. Observe a fully receipted passing PR and a deliberately uncovered
   substantive change failing on a test PR. Record both runs. Restore the
   passing state. Review capacity, outages, current failing gates, and the
   effect of requiring an up-to-date branch with the maintainers.
5. When the target is eligible and checks are healthy, the owner activates
   the reviewed rule. Record the ruleset ID, actor, timestamp, enabled
   rules, exact contexts, app IDs, and rollback configuration.

## Verify the setting and the effective rules

Using authenticated read access, list repository rulesets with inherited
rules included, inspect the selected ruleset by ID, then read the active
rules for the concrete default branch. Check conventional branch protection
separately. The examples below target this public repository. Substitute the
repository and URL-encoded default branch for each other target.

```sh
gh api --paginate 'repos/Quirk-Systems/.github/rulesets?includes_parents=true&per_page=100'
gh api repos/Quirk-Systems/.github/rulesets/RULESET_ID
gh api --paginate 'repos/Quirk-Systems/.github/rules/branches/main?per_page=100'
gh api repos/Quirk-Systems/.github/branches/main/protection
```

Match the effective rule types, parameters and source IDs to the expected
rules for that branch. A disabled/evaluating ruleset can exist with no active
rules. A denied call, incomplete list, or redacted bypass policy is recorded
as unknown. Use an appropriately privileged readback for the missing detail.
A plan warning, local validation or a green workflow supplies no evidence of
server-side enforcement. See the [rules API](https://docs.github.com/en/rest/repos/rules).

## Rollback

Restore the exported settings of the rule changed in this rollout. For a new
standalone rule, disable it, or return it to Evaluate where supported. Keep
stricter pre-existing protections intact, re-read the effective rules, and
record the change and reason. Repair a failing check at a reviewed policy
revision and pin consumers to its full SHA before reactivating.
