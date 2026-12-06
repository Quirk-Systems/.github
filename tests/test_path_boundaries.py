"""New independent path-boundary probes; not part of the original suite."""
import unittest
from scripts.quirk_disposition import classify

class PathBoundaryTests(unittest.TestCase):
    def test_invalid_path_inputs(self):
        for path in ("a\x00b.py", "C:/outside.py", "C:outside.py"):
            with self.subTest(path=repr(path)):
                expected = {"head":"a"*40,"paths":[path],"kind":"hosted"}
                report = {**expected,"configured":True,"executed":True,"conclusion":"success","executed_steps":1,"current":True,"receipt_ref":"fixture:r1"}
                self.assertEqual(classify(expected, report)["evidence_state"], "INVALID")

    def test_report_rejects_invalid_extras(self):
        for path in ("a\x00b.py", "C:/outside.py", "C:outside.py"):
            with self.subTest(path=repr(path)):
                expected = {"head":"a"*40,"paths":["scripts/example.py"],"kind":"hosted"}
                report = {**expected,"paths":["scripts/example.py",path],"configured":True,"executed":True,"conclusion":"success","executed_steps":1,"current":True,"receipt_ref":"fixture:r1"}
                self.assertEqual(classify(expected, report)["evidence_state"], "COVERAGE_UNESTABLISHED")

    def test_relative_valid_paths_preserved(self):
        for path in ("scripts/example.py", "docs/é.md", "README.md", "docs/x:y.md"):
            with self.subTest(path=repr(path)):
                expected = {"head":"a"*40,"paths":[path],"kind":"hosted"}
                report = {**expected,"configured":True,"executed":True,"conclusion":"success","executed_steps":1,"current":True,"receipt_ref":"fixture:r1"}
                result=classify(expected,report)
                self.assertEqual(result["recommendation"], "ADVANCE_TO_REVIEW")
                self.assertEqual(result["authority_effect"],"none")
