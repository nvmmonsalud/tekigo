"""Verdict explanations must use the selected snapshot, including its test indexes."""
import json
from pathlib import Path
from subprocess import run
import sys
import tempfile
import unittest

from workflow_evidence import explain


class WorkflowEvidence(unittest.TestCase):
    def setUp(self):
        self.step = {"id": "2.1", "ja": "請求受理", "en": "Receive claim", "status": "partial",
                     "refs": ["receive", "send"], "evidence": {"receive": [1], "send": []},
                     "outcome": "accepted", "limit": "Physical receipt is unmapped."}
        self.report = {"revision": "saved", "testCount": 2, "skipped": 0, "tests": ["test_send", "test_receive"],
                       "functions": {"receive": {"path": "product.py", "line": 1, "tests": [1]},
                                     "send": {"path": "product.py", "line": 5, "tests": [0]}},
                       "flows": [{"branches": [{"steps": [self.step]}]}]}

    def test_observed_call_differs_from_required_return(self):
        reason = explain(self.report, "2.1")
        for detail in ("Partial", "test_receive", "product.py:1", "accepted", "required return was not observed",
                       "Physical receipt is unmapped."):
            self.assertIn(detail, reason)
        self.assertNotIn("Witness: test_send", reason)
        self.report["functions"]["send"]["tests"] = []
        self.assertIn("No test call was observed", explain(self.report, "2.1"))

    def test_indexed_missing_and_unmapped(self):
        self.report["testCount"] = 0
        self.step.update(status="untested", evidence={}, refs=["receive", "absent"])
        reason = explain(self.report, "2.1")
        self.assertIn("No test execution was measured", reason)
        self.assertIn("Function missing from source index", reason)
        self.assertNotIn("No test call was observed", reason)
        self.step.update(status="gap", refs=[])
        self.assertIn("No function is mapped", explain(self.report, "2.1"))

    def test_cli_accepts_artifacts_and_saved_imports(self):
        cli = [sys.executable, str(Path(__file__).with_name("workflow_evidence.py")), "explain"]
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            version = "1" * 32
            artifact = store / "workflow-evidence.json"
            artifact.write_text(json.dumps(self.report))
            snapshot = store / version / "docs/workflow/coverage.js"
            snapshot.parent.mkdir(parents=True)
            snapshot.write_text("const workflowCoverage = " + artifact.read_text() + ";\n")
            expected = run([*cli, "2.1", "--report", artifact], capture_output=True, text=True, check=True)
            actual = run([*cli, "2.1", "--workspace", store, "--import-id", version], capture_output=True, text=True, check=True)
            self.assertEqual(expected.stdout, actual.stdout)
            unknown = run([*cli, "absent", "--report", artifact], capture_output=True, text=True)
            self.assertEqual(unknown.returncode, 2)
            self.assertIn("Unknown activity ID", unknown.stderr)
