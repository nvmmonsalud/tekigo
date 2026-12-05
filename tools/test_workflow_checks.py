"""Regression checks for case semantics, full reference coverage and import history."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

try:
    from . import workflow_checks as checks
except ImportError:
    import workflow_checks as checks

from subprocess import run

ROOT = Path(__file__).resolve().parents[1]


def read_report(path):
    return json.loads(path.read_text().removeprefix("const workflowCoverage = ").removesuffix(";\n"))


class WorkflowChecks(unittest.TestCase):
    def test_delivery_requires_the_matching_receipt(self):
        report = read_report(ROOT / "docs/workflow/coverage.js")
        index = checks.steps(report)
        for key in ("4.12", "4.11", "11.5", "11.9", "12.2", "12.6", "14.3"):
            step = index[key]
            self.assertEqual(step["status"], "covered", key)
            self.assertTrue(step["evidence"]["exchange.Correspondence.deliver"], key)
        for key in ("2.13", "2.15"):
            self.assertTrue(report["functions"]["exchange.TrackedPost.send"]["tests"])
            self.assertEqual(index[key]["evidence"]["exchange.TrackedPost.send"], [])
            self.assertEqual(index[key]["status"], "untested")
        self.assertEqual(index["14.2"]["status"], "covered")
        self.assertTrue(index["14.2"]["evidence"]["settlement.Settlement._subtotals"])

    def test_fixed_reference_and_measured_outcomes(self):
        catalog = read_report(ROOT / "docs/workflow/coverage.js")
        index = checks.steps(catalog)
        self.assertEqual(set(index), set(checks.PROOF))
        self.assertEqual((len(catalog["flows"]), len(index)), (8, 94))
        for flow in catalog["flows"]:
            for branch in flow["branches"]:
                self.assertIn(" / ", branch["acceptance"])
        spec = json.loads((ROOT / "data/spec/v2.0.json").read_text())["requirements"]
        requirements = {r["id"]: r for r in catalog["requirements"]}
        self.assertEqual(set(requirements), {r["id"] for r in spec})
        self.assertEqual(sum(r["business"] == "0" for r in requirements.values()), 230)
        self.assertIn("notAdopted", requirements["0270399"])
        self.assertNotIn("notAdopted", requirements["0270001"])
        payment_ids = {f["id"] for f in catalog["features"] if f["business"] == "6"}
        self.assertEqual(payment_ids, {"0270298", "0270304", "0270310", "0270313", "0270314",
                                       "0270317", "0270324", "0270448", "0270449"})
        self.assertEqual(next(f["business"] for f in catalog["features"] if f["id"] == "0270412"), "2")
        complete, defect, injected = catalog["verification"]["cases"]
        self.assertTrue(complete["reviewHandoff"])
        self.assertFalse(defect["reviewHandoff"])
        self.assertEqual(defect["checks"]["2.6"], "pass")
        self.assertEqual(defect["checks"]["2.8"], "pass")
        self.assertEqual(defect["checks"]["2.9"], "unknown")
        self.assertEqual(complete["observed"], ["2.2", "2.3", "2.4"])
        self.assertEqual(defect["observed"], ["2.2", "2.3", "2.4", "2.5", "2.6", "2.8"])
        self.assertEqual(defect["order"], [])
        self.assertEqual([k for k, v in injected["checks"].items() if v == "missing"], ["2.5", "2.6"])

    def test_wrong_branch_and_invalid_proof(self):
        index = checks.steps(json.loads((ROOT / "docs/workflow/catalog.json").read_text()))
        case = {"id": "revision", "required": ["4.7"], "forbidden": ["4.8"], "monitored": ["4.7"],
                "events": [{"step": "4.8", "proof": "record"}]}
        self.assertEqual(checks.evaluate(case, index, "supplied")["checks"], {"4.7": "missing", "4.8": "unexpected"})
        case["events"] = [{"step": "4.12", "proof": "artifact"}]
        with self.assertRaises(ValueError):
            checks.evaluate(case, index, "supplied")

    def test_project_mapping_and_case_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base / "source"
            src.mkdir()
            store = base / "store"
            (src / "payment.py").write_text("def settle():\n    return True\n")
            profile = {"project": "benefits", "mappings": {"12.2": ["payment.settle"]},
                       "cases": [{"id": "transfer", "required": ["12.2"], "monitored": ["12.2"], "events": []}]}
            def snapshot():
                (src / "workflow-profile.json").write_text(json.dumps(profile))
                output = run([sys.executable, ROOT / "tools/workflow_import.py", "--workspace", store,
                              "import", "--static-only", "--source", src], capture_output=True, text=True, check=True)
                return read_report(Path(output.stdout.splitlines()[-1]).parent / "workflow/coverage.js")
            first = snapshot()
            self.assertEqual(checks.steps(first)["12.2"]["status"], "untested")
            profile["mappings"]["12.2"] = []
            profile["cases"][0]["events"] = [{"step": "12.2", "proof": "ack"}]
            second = snapshot()
            delta = second["comparison"]
            self.assertEqual(delta["id"], first["importInfo"]["id"])
            self.assertEqual(delta["steps"][0]["step"], "12.2")
            self.assertEqual(delta["cases"][0]["before"]["checks"]["12.2"], "missing")
            self.assertEqual(delta["cases"][0]["after"]["checks"]["12.2"], "pass")
            profile["project"] = "separate"
            self.assertNotIn("comparison", snapshot())
            (src / "payment.py").unlink()
            (src / "payment.ts").write_text("export const settle = true;")
            report = snapshot()
            self.assertEqual(report["importInfo"]["state"], "inventory")
            self.assertIn("source/payment.ts", report["files"])
            self.assertEqual(report["verification"]["cases"][0]["checks"]["12.2"], "pass")


if __name__ == "__main__":
    unittest.main()
