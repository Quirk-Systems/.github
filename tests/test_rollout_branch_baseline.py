import copy
import json
import unittest

from scripts.rollout_branch_baseline import TEMPLATE, rollout


class GitHub:
    def __init__(self):
        self.repo = {"full_name": "Quirk-Systems/demo", "visibility": "public",
                     "archived": False, "fork": False, "default_branch": "main"}
        self.branch = {"name": "main", "commit": {"sha": "a" * 40}, "protected": False}
        self.branches = [self.branch]
        self.definitions = []
        self.effective = []
        self.writes = []
        self.readback_fails = False

    def __call__(self, path, *, pages=False, body=None):
        base = "repos/Quirk-Systems/demo"
        if path == base:
            return self.repo
        if path == base + "/branches?per_page=1":
            return self.branches
        if path == base + "/branches/main":
            return self.branch
        if path == base + "/rulesets?includes_parents=true&per_page=100" and pages:
            return self.definitions
        if path == base + "/rules/branches/main?per_page=100" and pages:
            if self.readback_fails and self.writes:
                raise RuntimeError("readback unavailable")
            return self.effective
        if path == base + "/rulesets" and body:
            self.writes.append(copy.deepcopy(body))
            detail = dict(body, id=42, source=self.repo["full_name"], source_type="Repository")
            self.definitions.append(detail)
            self.effective = [dict(rule, ruleset_id=42) for rule in detail["rules"]]
            return {"id": 42}
        if path == base + "/rulesets/42":
            return self.definitions[0]
        raise AssertionError(path)


class RolloutTests(unittest.TestCase):
    def test_preview_and_idempotent_apply(self):
        api = GitHub()
        self.assertEqual(rollout("demo", api=api)["status"], "eligible")
        self.assertFalse(api.writes)
        self.assertEqual(rollout("demo", True, api)["status"], "verified-active")
        self.assertEqual(rollout("demo", True, api)["wrote_settings"], False)
        expected = json.loads(TEMPLATE.read_text())
        self.assertEqual(api.writes, [dict(expected, enforcement="active")])

    def test_noneligible_repositories_are_untouched(self):
        for field, value in [("visibility", "private"), ("fork", True), ("archived", True)]:
            with self.subTest(field=field):
                api = GitHub()
                api.repo[field] = value
                self.assertEqual(rollout("demo", True, api)["status"], "outside-public-originals")
                self.assertFalse(api.writes)
        api = GitHub()
        api.branches.clear()
        self.assertEqual(rollout("demo", True, api)["status"], "empty-repository")
        self.assertFalse(api.writes)

    def test_existing_protection_or_staged_definition_requires_inspection(self):
        api = GitHub()
        api.branch["protected"] = True
        self.assertEqual(rollout("demo", True, api)["status"], "review-existing-protection")
        api.branch["protected"] = False
        api.effective = [{"type": "required_status_checks", "ruleset_id": 34}]
        self.assertEqual(rollout("demo", True, api)["status"], "review-existing-protection")
        api.definitions = [dict(json.loads(TEMPLATE.read_text()), id=42, source=api.repo["full_name"],
                                source_type="Repository")]
        self.assertEqual(rollout("demo", True, api)["status"], "review-existing-definition")
        self.assertFalse(api.writes)

    def test_readback_requires_the_right_source_and_visible_empty_bypass(self):
        api = GitHub()
        rollout("demo", True, api)
        for rule in api.effective:
            rule["ruleset_id"] = 303
        self.assertEqual(rollout("demo", True, api)["status"], "review-existing-definition")
        for rule in api.effective:
            rule["ruleset_id"] = 42
        del api.definitions[0]["bypass_actors"]
        self.assertEqual(rollout("demo", True, api)["status"], "review-existing-definition")
        self.assertEqual(len(api.writes), 1)

    def test_incomplete_readback_returns_created_id_and_never_reposts(self):
        api = GitHub()
        api.readback_fails = True
        result = rollout("demo", True, api)
        self.assertEqual(result["status"], "created-readback-incomplete")
        self.assertEqual(result["ruleset_id"], 42)
        self.assertEqual(len(api.writes), 1)

    def test_rejects_cross_owner_and_redirects(self):
        api = GitHub()
        with self.assertRaises(ValueError):
            rollout("other/repo", True, api)
        api.repo["full_name"] = "other/demo"
        with self.assertRaises(ValueError):
            rollout("demo", True, api)
        self.assertFalse(api.writes)

    def test_existing_definition_refuses_changed_default(self):
        api = GitHub()
        rollout("demo", True, api)

        def drift(path, **kwargs):
            response = copy.deepcopy(api(path, **kwargs))
            if path.endswith("/rulesets/42"):
                api.repo["default_branch"] = "release"
            return response

        result = rollout("demo", True, drift)
        self.assertEqual(result["status"], "review-changed-target")
        self.assertFalse(result["wrote_settings"])
        self.assertEqual(len(api.writes), 1)

    def test_prewrite_drift_stops_before_post(self):
        for change in ("default", "classic", "effective", "definition", "head"):
            with self.subTest(change=change):
                api = GitHub()
                changed = False

                def drift(path, **kwargs):
                    nonlocal changed
                    response = copy.deepcopy(api(path, **kwargs))
                    if not changed and "/rules/branches/" in path:
                        changed = True
                        if change == "default":
                            api.repo["default_branch"] = "release"
                        elif change == "classic":
                            api.branch["protected"] = True
                        elif change == "effective":
                            api.effective = [{"type": "required_status_checks", "ruleset_id": 34}]
                        elif change == "definition":
                            api.definitions = [dict(json.loads(TEMPLATE.read_text()), id=42,
                                                    source=api.repo["full_name"], source_type="Repository")]
                        else:
                            api.branch["commit"]["sha"] = "b" * 40
                    return response

                result = rollout("demo", True, drift)
                self.assertEqual(result["status"], "review-changed-target")
                self.assertFalse(result["wrote_settings"])
                self.assertFalse(api.writes)

    def test_postwrite_drift_preserves_created_id_without_retry(self):
        api = GitHub()

        def drift(path, **kwargs):
            response = copy.deepcopy(api(path, **kwargs))
            if path.endswith("/rulesets/42"):
                api.repo["default_branch"] = "release"
            return response

        result = rollout("demo", True, drift)
        self.assertEqual(result["status"], "created-readback-incomplete")
        self.assertEqual(result["ruleset_id"], 42)
        self.assertTrue(result["wrote_settings"])
        self.assertEqual(len(api.writes), 1)
