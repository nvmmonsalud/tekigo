"""Document preparation, approval, pinned reruns and provider limits."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import workflow_documents as docs
import workflow_import as imports
try:
    from openpyxl import Workbook
    from pypdf import PdfWriter
except ImportError:
    Workbook = PdfWriter = None


@unittest.skipUnless(Workbook and PdfWriter, "install tools/requirements-workflow.txt")
class DocumentWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = self.root / "store"
        self.excel, self.pdf = self.root / "features.xlsx", self.root / "flow.pdf"
        book = Workbook()
        book.active.append(["Feature ID", "Business ID", "Requirement"])
        book.active.append(["F01", "1", "審査する"])
        book.active.append(["F02", "2", "通知する"])
        book.save(self.excel)
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        writer.write(self.pdf)
        self.rows = [dict(business="1", businessJa="審査", businessEn="Review", branchJa="受付", branchEn="Intake",
                          acceptance="", id="2.3", ja="確認", en="Check", page=1, previous=[], proof="receipt")]

    def test_bundled_extraction_is_offline(self):
        catalog = docs.bundled()
        with patch.object(docs.request, "urlopen", side_effect=AssertionError):
            item = docs.draft(self.store, docs.ROOT / "data/raw/jidouteate_kinou_v2.0.xlsx",
                              docs.ROOT / "data/raw/workflow" / catalog["source"])
        self.assertEqual((len(item["requirements"]), len(item["rows"]), item["providerRequests"]), (406, 94, 0))
        self.assertTrue(all(r["sheet"] and r["row"] for r in item["requirements"]))
        self.assertEqual(docs.active(self.store), "bundled")
        docs.approve(self.store, item["id"], item["rows"])
        self.assertFalse(docs.load_version(self.store)["catalog"]["customWorkflow"])

    def test_review_and_reuse_after_replacement(self):
        source = self.root / "project"
        (source / "tests").mkdir(parents=True)
        (source / "product").mkdir()
        (source / "product/__init__.py").touch()
        (source / "tests/__init__.py").touch()
        (source / "tests/test_review.py").write_text("import unittest\nclass Review(unittest.TestCase):\n    def test_receipt(self):\n        self.assertTrue(True)\n")
        payload = {"status": "completed", "output": [{"content": [{"type": "output_text", "text": json.dumps(
            {"rows": self.rows, "warnings": ["Review the incoming arrow."]})}]}]}
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test"}), patch.object(docs.request, "urlopen", return_value=BytesIO(json.dumps(payload).encode())) as call:
            item = docs.draft(self.store, self.excel, self.pdf)
        self.assertEqual(call.call_count, 1)
        sent = json.loads(call.call_args.args[0].data)
        self.assertFalse(sent["store"])
        self.assertEqual(sent["input"][0]["content"][0]["type"], "input_file")
        self.assertNotIn("F01", str(sent))
        rows = deepcopy(item["rows"])
        rows[0]["previous"] = ["absent"]
        with self.assertRaisesRegex(ValueError, "predecessor"):
            docs.approve(self.store, item["id"], rows)
        self.assertEqual(docs.active(self.store), "bundled")
        rows[0].update(previous=[], en="Reviewed activity")
        with patch.object(docs.request, "urlopen", side_effect=AssertionError):
            docs.approve(self.store, item["id"], rows)
            run = imports.import_source(self.store, source, execute=False, document_version=item["id"])
            def report(run):
                return imports.read_report(self.store / run["id"] / "docs/workflow/coverage.js")
            fixed_run = imports.import_source(self.store, source, execute=False)
            fixed_report = report(fixed_run)
            self.assertEqual(len(fixed_report["requirements"]), 406)
            self.assertEqual(sum(len(b["steps"]) for f in fixed_report["flows"] for b in f["branches"]), 94)
            self.assertNotIn("comparison", fixed_report)
            self.assertNotIn("baselineId", fixed_run)
            result = report(run)
            step = result["flows"][0]["branches"][0]["steps"][0]
            self.assertEqual((step["en"], step["status"], result["verification"]["proofs"]["2.3"]), ("Reviewed activity", "gap", "receipt"))
            self.assertEqual([r["id"] for r in result["requirements"]], ["F01", "F02"])
            self.assertEqual(result["checklistBusinesses"][0]["id"], "2")
            self.assertIn("comparison", report(imports.import_source(self.store, source, execute=False, document_version=item["id"])))
            fixed = docs.ROOT / "data/raw/workflow" / docs.bundled()["source"]
            updated = docs.draft(self.store, self.excel, fixed)
            stale = docs.draft(self.store, self.excel, fixed)
            docs.approve(self.store, updated["id"], updated["rows"])
            with self.assertRaisesRegex(ValueError, "active documents changed"):
                docs.approve(self.store, stale["id"], stale["rows"])
            self.assertNotIn("comparison", report(imports.import_source(self.store, source, execute=False, document_version=updated["id"])))
            self.assertIn("comparison", report(imports.import_source(self.store, source, execute=False)))
            rerun = imports.reanalyze(self.store, run["id"])
            self.assertEqual(rerun["baselineId"], item["id"])
            self.assertEqual(report(rerun)["verification"]["proofs"]["2.3"], "receipt")

    def test_provider_budget_and_failure_leave_active_version_untouched(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            with self.assertRaisesRegex(ValueError, "requests: 0"):
                docs.draft(self.store, self.excel, self.pdf)
        limited = HTTPError(docs.PROVIDER, 429, "limited", {"Retry-After": "120"}, None)
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test"}), patch.object(docs.request, "urlopen", side_effect=limited) as call:
            with self.assertRaisesRegex(ValueError, "429.*requests: 1"):
                docs.draft(self.store, self.excel, self.pdf)
            with self.assertRaisesRegex(ValueError, "requests: 0"):
                docs.draft(self.store, self.excel, self.pdf)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(docs.active(self.store), "bundled")
