"""Regression test for isolated source-only imports and optional measured reports."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).with_name("workflow_import.py")


class ManualSourceImport(unittest.TestCase):
    def test_shared_calls_are_attributed_to_the_executing_business(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source, workspace = base / "sut", base / "store"
            product, tests = source / "product", source / "tests"
            for folder in (product, tests):
                folder.mkdir(parents=True)
                (folder / "__init__.py").touch()
            (product / "common.py").write_text("def work():\n    return True\n")
            (product / "jobs.py").write_text(
                "from .common import work as shared\n"
                "def intake():\n    return shared()\n"
                "def payment(flag):\n    return flag and shared()\n")
            (tests / "test_jobs.py").write_text(
                "import unittest\nfrom product.jobs import intake, payment\n"
                "class Jobs(unittest.TestCase):\n    def test_both(self):\n"
                "        self.assertTrue(intake())\n        self.assertFalse(payment(False))\n")
            (source / "workflow-profile.json").write_text(json.dumps({
                "mappings": {"2.3": ["jobs.intake"], "11.1": ["jobs.payment"]}}))
            for flags in (["--static-only"], ["--run-tests"]):
                proc = subprocess.run([sys.executable, str(CLI), "--workspace", str(workspace), "import",
                                       "--source", str(source), *flags], check=True, capture_output=True, text=True)
                report = Path(proc.stdout.splitlines()[-1]).parent / "workflow/coverage.js"
                data = json.loads(report.read_text().removeprefix("const workflowCoverage = ").removesuffix(";\n"))
                shared = data["shared"]
                self.assertEqual(shared["measured"], flags == ["--run-tests"])
                row, = shared["functions"]
                self.assertEqual(row["symbol"], "common.work")
                intake, payment = row["calls"]
                self.assertEqual((intake["business"], payment["business"]), ("1", "6"))
                self.assertTrue(intake["static"] and payment["static"])
                self.assertEqual(bool(intake["tests"]), flags == ["--run-tests"])
                self.assertEqual(payment["tests"], [])

    def test_static_then_tested_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src, workspace = base / "external", base / "workspace"
            product, tests = src / "product", src / "tests"
            product.mkdir(parents=True)
            tests.mkdir()
            for folder in (product, tests):
                (folder / "__init__.py").touch()
            (product / "intake.py").write_text("def check_application():\n    return 'accepted'\n")
            (tests / "test_intake.py").write_text(
                "from unittest import TestCase\nfrom product.intake import check_application\n"
                "class Intake(TestCase):\n    def test_check(self):\n"
                "        self.assertEqual(check_application(), 'accepted')\n"
            )
            (src / "mapping.json").write_text(json.dumps({
                "custom": {"kind": "code", "ref": "product/intake.py:check_application",
                           "tests": ["tests/test_intake.py:Intake.test_check"]},
                "unresolved": {"kind": "code", "ref": "other/intake.py:check_application", "tests": []},
                "omitted": {"kind": "not_adopted", "ref": "Outside scope", "tests": []},
            }))
            def invoke(*args):
                subprocess.run([sys.executable, str(CLI), "--workspace", str(workspace), *args],
                               cwd=base, capture_output=True, text=True, check=True)
            def report(meta):
                docs = workspace / meta["id"] / "docs"
                for asset in ("workflow-language.js", "workflow-requirements.js", "workflow/typography.css",
                              "workflow/fonts/inter-latin.woff2", "workflow/fonts/OFL.txt"):
                    self.assertTrue((docs / asset).is_file())
                script = (docs / "workflow/coverage.js").read_text()
                data = json.loads(script.removeprefix("const workflowCoverage = ").removesuffix(";\n"))
                self.assertEqual([f["id"] for f in data["features"]], ["custom", "unresolved"])
                self.assertEqual(data["features"][0]["refs"][0]["symbol"], "intake.check_application")
                self.assertEqual(data["features"][0]["tests"], ["tests/test_intake.py:Intake.test_check"])
                self.assertIsNone(data["features"][1]["refs"][0]["symbol"])
                step = next(s for f in data["flows"] for b in f["branches"] for s in b["steps"] if s["id"] == "2.3")
                return data["testCount"], step["status"]
            invoke("import", "--source", str(src), "--static-only")
            first = json.loads(next(workspace.glob("*/import.json")).read_text())
            self.assertEqual(report(first), (0, "untested"))
            (product / "intake.py").write_text("raise AssertionError('original folder must not be used')\n")
            invoke("analyze", first["id"], "--run-tests")
            snapshots = [json.loads(p.read_text()) for p in workspace.glob("*/import.json")]
            second = next(item for item in snapshots if item["state"] == "tested")
            self.assertEqual(second["parent"], first["id"])
            self.assertEqual(second["sourceHash"], first["sourceHash"])
            self.assertEqual(second["documentHash"], first["documentHash"])
            self.assertEqual(report(second), (1, "covered"))
            self.assertEqual(report(first), (0, "untested"))


if __name__ == "__main__":
    unittest.main()
