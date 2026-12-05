"""Authored fixtures for the candidate QC-110 evidence-status helper."""
import unittest

from scripts.quirk_disposition import classify


class DispositionTests(unittest.TestCase):
    def setUp(self):
        self.expected = {"head": "a" * 40, "paths": ["scripts/example.py"], "kind": "hosted"}
        self.report = {
            "configured": True, "executed": True, "conclusion": "success",
            "executed_steps": 2, "head": "a" * 40,
            "paths": ["scripts/example.py", "tests/test_example.py"],
            "kind": "hosted", "current": True, "receipt_ref": "fixture:receipt-1",
        }

    def check(self, state, **overrides):
        result = classify(self.expected, {**self.report, **overrides})
        self.assertEqual(result["evidence_state"], state)
        self.assertFalse(result["independently_verified"])
        self.assertEqual(result["authority_effect"], "none")
        return result

    def test_configured_not_run(self):
        self.check("CONFIGURED_NOT_RUN", executed=False)

    def test_missing_configuration(self):
        self.check("UNESTABLISHED", configured=None)

    def test_failed_blocked(self):
        for conclusion in ["failure", "cancelled", "timed_out", "action_required", "stale"]:
            with self.subTest(conclusion=conclusion):
                self.check("FAILED_OR_BLOCKED", conclusion=conclusion)

    def test_not_run_conclusions(self):
        for conclusion in ["skipped", "neutral", "pending", "queued", "in_progress", None]:
            with self.subTest(conclusion=conclusion):
                self.check("NOT_RUN", conclusion=conclusion)

    def test_unknown_and_invalid(self):
        self.check("UNKNOWN_CONCLUSION", conclusion="green")
        self.check("INVALID", conclusion=[])

    def test_zero_or_malformed_steps(self):
        for steps in (0, -1, True, None, "1"):
            with self.subTest(steps=steps):
                self.check("EXECUTION_UNESTABLISHED", executed_steps=steps)

    def test_wrong_revision(self):
        self.check("REVISION_MISMATCH", head="b" * 40)

    def test_wrong_coverage(self):
        for paths in ([], ["README.md"], ["../scripts/example.py"], ["scripts/example.py"] * 2):
            with self.subTest(paths=paths):
                self.check("COVERAGE_UNESTABLISHED", paths=paths)

    def test_fixture_does_not_prove_hosted(self):
        self.check("EVIDENCE_KIND_MISMATCH", kind="fixture")

    def test_stale_or_unknown_freshness(self):
        for current in (False, None, 1):
            with self.subTest(current=current):
                self.check("FRESHNESS_UNESTABLISHED", current=current)

    def test_missing_receipt(self):
        self.check("MISSING_RECEIPT", receipt_ref=" ")

    def test_valid_report_only_eligible_for_review(self):
        result = self.check("REPORTED_SUCCESS_ELIGIBLE_FOR_REVIEW")
        self.assertEqual(result["recommendation"], "ADVANCE_TO_REVIEW")

    def test_invalid_expected(self):
        for expected in (None, {}, {**self.expected, "head": "main"},
                         {**self.expected, "paths": "scripts/example.py"},
                         {**self.expected, "kind": []}):
            with self.subTest(expected=expected):
                result = classify(expected, self.report)
                self.assertEqual(result["evidence_state"], "INVALID")
                self.assertEqual(result["authority_effect"], "none")


if __name__ == "__main__":
    unittest.main()
