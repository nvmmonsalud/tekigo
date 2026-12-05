"""Hand-written status receipt tests: synthetic JSON, offline, no oracle imports."""
import copy
import json
import unittest

from jidou_kit.status import StatusLedger


def application():
    return {"household": {"id": "H001", "children": [{"id": "c1", "birth_date": "2017-05-10"}],
                          "income": {"2023": 3000000}, "dependents": 1, "elderly_dependents": 0,
                          "claimant": {"employee": False, "jan1_resident_here": {"2024": True}}},
            "submitted": ["genkyotodoke"]}


def row(number=1):
    return {"受付番号": "SYN20240601%04d" % number, "受付日": "2024-06-01", "application": application()}


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.ledger = StatusLedger()
        self.row = row()
        self.receipt = self.row["受付番号"]

    # 機能ID: 0270273
    def test_register_update_inquire_delete(self):
        record = self.ledger.register(self.receipt, self.row["受付日"], self.row["application"])
        self.assertEqual(record, dict(self.row, source="manual", status="受付完了"))
        updated = self.ledger.update(self.receipt, {"受付日": "2024-06-02"})
        self.assertEqual(updated["受付日"], "2024-06-02")
        self.assertEqual(self.ledger.get(self.receipt), updated)
        self.ledger.delete(self.receipt)
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)
        with self.assertRaises(KeyError):
            self.ledger.update(self.receipt, {})
        with self.assertRaises(KeyError):
            self.ledger.delete(self.receipt)

    # 機能ID: 0270273
    def test_caller_cannot_mutate_stored_application(self):
        record = self.ledger.register(self.receipt, self.row["受付日"], self.row["application"])
        self.row["application"]["submitted"].clear()
        record["application"]["household"]["children"].clear()
        queried = self.ledger.get(self.receipt)
        queried["application"]["household"]["claimant"]["employee"] = True
        self.assertEqual(self.ledger.get(self.receipt)["application"], application())

    # 機能ID: 0270273
    def test_duplicate_and_failed_update_preserve_record(self):
        original = self.ledger.register(self.receipt, self.row["受付日"], self.row["application"])
        with self.assertRaises(ValueError):
            self.ledger.register(self.receipt, "2024-06-03", application())
        for changes in ({"受付日": "2024-02-30"}, {"受付番号": row(2)["受付番号"]},
                        {"status": "approved"}, {"application": {}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.ledger.update(self.receipt, changes)
            self.assertEqual(self.ledger.get(self.receipt), original)

    # 機能ID: 0270273
    def test_bad_shape_rejected_before_registration(self):
        bad_apps = []
        for path, key, value in (((), "name", "SYN-NAME"), (("household",), "address", "SYN-ADDRESS"),
                                 (("household", "claimant"), "my_number", "SYN-NUMBER")):
            app = application()
            target = app
            for part in path:
                target = target[part]
            target[key] = value
            bad_apps.append(app)
        bad_apps.extend([None, [], {"household": {}, "submitted": []}])
        for app in bad_apps:
            with self.subTest(app=app), self.assertRaises(ValueError):
                self.ledger.register(self.receipt, self.row["受付日"], app)
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)

    # 機能ID: 0270277
    def test_amend_content_and_date_after_receipt_complete(self):
        completed = self.ledger.register(self.receipt, self.row["受付日"], application())
        self.assertEqual(completed["status"], "受付完了")
        changed = application()
        changed["household"]["claimant"]["employee"] = True
        changed["submitted"].append("health_insurance_proof")
        amended = self.ledger.amend(self.receipt, {"受付日": "2024-06-03", "application": changed})
        self.assertEqual(amended["application"], changed)
        self.assertEqual(amended["受付日"], "2024-06-03")
        self.assertEqual(amended["status"], "受付完了")
        changed["submitted"].clear()
        self.assertEqual(self.ledger.get(self.receipt), amended)
        self.assertNotIn("approved", amended)

    # 機能ID: 0270277
    def test_invalid_amendment_keeps_completed_content(self):
        before = self.ledger.register(self.receipt, self.row["受付日"], application())
        with self.assertRaises(ValueError):
            self.ledger.amend(self.receipt, {"application": {"household": {}, "submitted": []}})
        self.assertEqual(self.ledger.get(self.receipt), before)
        with self.assertRaises(KeyError):
            self.ledger.amend(row(2)["受付番号"], {"受付日": "2024-06-03"})

    # 機能ID: 0270275
    def test_online_import_retains_declaration_and_receipt_date(self):
        result = self.ledger.import_online(self.row)
        self.assertEqual(result["state"], "imported")
        self.assertIsNone(result["warning"])
        self.assertEqual(result["record"], dict(self.row, source="online", status="受付完了"))
        self.row["application"]["submitted"].clear()
        result["record"]["application"]["household"]["children"].clear()
        self.assertEqual(self.ledger.get(self.receipt)["application"], application())

    # 機能ID: 0270275
    def test_online_invalid_or_duplicate_import_is_atomic(self):
        before = self.ledger.import_online(self.row)["record"]
        invalid = row(2)
        invalid["受付日"] = "2024-02-30"
        extra = row(2)
        extra["filing_required"] = True
        for value in (self.row, invalid, extra, {"shinsei": {}, "application": application()}, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.ledger.import_online(value)
        self.assertEqual(self.ledger.get(self.receipt), before)
        with self.assertRaises(KeyError):
            self.ledger.get(row(2)["受付番号"])

    # 機能ID: 0270276
    def test_exempt_online_warns_then_staff_reflects(self):
        pending = self.ledger.import_online(self.row, filing_required=False)
        self.assertEqual(pending["state"], "pending_decision")
        self.assertIn("提出不要", pending["warning"])
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)
        pending["row"]["application"]["submitted"].clear()
        self.row["application"]["household"]["children"].clear()
        with self.assertRaises(ValueError):
            self.ledger.decide_import(self.receipt, "yes")
        accepted = self.ledger.decide_import(self.receipt, True)
        self.assertEqual(accepted["state"], "imported")
        self.assertEqual(self.ledger.get(self.receipt)["application"], application())
        with self.assertRaises(KeyError):
            self.ledger.decide_import(self.receipt, True)

    # 機能ID: 0270276
    def test_exempt_punch_can_be_discarded_without_reflecting(self):
        self.ledger.register(row(2)["受付番号"], "2024-06-01", application())
        before = self.ledger.get(row(2)["受付番号"])
        result = self.ledger.import_punch([self.row], filing_required=False)
        self.assertEqual(result["results"][0]["state"], "pending_decision")
        with self.assertRaises(ValueError):
            self.ledger.register(self.receipt, "2024-06-01", application())
        decision = self.ledger.decide_import(self.receipt, False)
        self.assertEqual(decision["state"], "discarded")
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)
        self.assertEqual(self.ledger.get(row(2)["受付番号"]), before)
        self.assertEqual(self.ledger.import_online(self.row)["state"], "imported")

    # 機能ID: 0270274
    def test_punch_import_registers_every_valid_row(self):
        rows = [row(1), row(2)]
        result = self.ledger.import_punch(rows)
        self.assertEqual(result["errors"], [])
        self.assertEqual(len(result["results"]), 2)
        for value, imported in zip(rows, result["results"]):
            self.assertEqual(imported["state"], "imported")
            self.assertEqual(imported["record"], dict(value, source="punch", status="受付完了"))
            self.assertEqual(self.ledger.get(value["受付番号"]), imported["record"])
        rows[0]["application"]["submitted"].clear()
        self.assertEqual(self.ledger.get(self.receipt)["application"], application())

    # 機能ID: 0270274
    def test_punch_error_rolls_back_entire_batch(self):
        invalid = row(2)
        invalid["受付日"] = "2024-06-31"
        result = self.ledger.import_punch([self.row, invalid])
        self.assertEqual(result["results"], [])
        self.assertEqual(result["errors"], [{"row": 2, "field": "受付日", "code": "invalid_date"}])
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)
        self.assertEqual(self.ledger.import_punch([]), {"results": [], "errors": []})

    # 機能ID: 0270278
    def test_check_duplicate_batch_existing_and_pending_receipts(self):
        self.assertEqual(self.ledger.check_punch([row(), row()]),
                         [{"row": 2, "field": "受付番号", "code": "duplicate"}])
        self.ledger.import_online(row())
        self.ledger.import_online(row(2), filing_required=False)
        self.assertEqual(self.ledger.check_punch([row(), row(2)]),
                         [{"row": 1, "field": "受付番号", "code": "duplicate"},
                          {"row": 2, "field": "受付番号", "code": "duplicate"}])

    # 機能ID: 0270278
    def test_check_numbering_and_repeated_data_items(self):
        for receipt in ("123", "ABC202406010001", "SYN202402300001", "SYN202406010000",
                        "SYN20240601001", "SYN２０２４０６０１０００１", None):
            value = dict(row(), 受付番号=receipt)
            with self.subTest(receipt=receipt):
                self.assertEqual(self.ledger.check_punch([value]),
                                 [{"row": 1, "field": "受付番号", "code": "invalid_numbering"}])
        duplicate_doc = row()
        duplicate_doc["application"]["submitted"] *= 2
        duplicate_child = row(2)
        duplicate_child["application"]["household"]["children"] *= 2
        self.assertEqual(self.ledger.check_punch([duplicate_doc, duplicate_child]),
                         [{"row": 1, "field": "submitted", "code": "duplicate"},
                          {"row": 2, "field": "child.id", "code": "duplicate"}])

    # 機能ID: 0270278
    def test_check_bad_nested_types_returns_errors_without_mutation(self):
        bad_rows = []
        for key, value in (("children", None), ("income", []), ("claimant", "x"),
                           ("dependents", True), ("elderly_dependents", -1)):
            bad = row(len(bad_rows) + 1)
            bad["application"]["household"][key] = value
            bad_rows.append(bad)
        for bad in (None, [], {}, {"受付番号": "SYN202406010001"}):
            bad_rows.append(bad)
        snapshot = copy.deepcopy(bad_rows)
        errors = self.ledger.check_punch(bad_rows)
        self.assertEqual(len(errors), len(bad_rows))
        self.assertEqual(bad_rows, snapshot)
        self.assertEqual(self.ledger.check_punch({}), [{"row": 0, "field": "batch", "code": "expected_list"}])
        self.assertEqual(self.ledger.check_punch([row()]), [])
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)

    # 機能ID: 0270279
    def test_export_all_error_rows_as_json(self):
        bad = row(2)
        bad["受付日"] = "2024-02-30"
        text = self.ledger.export_errors([row(), row(), bad])
        self.assertEqual(json.loads(text), [{"row": 2, "field": "受付番号", "code": "duplicate"},
                                          {"row": 3, "field": "受付日", "code": "invalid_date"}])
        self.assertNotIn("H001", text)
        self.assertNotIn("3000000", text)
        self.assertEqual(json.loads(self.ledger.export_errors([row()])), [])
        with self.assertRaises(KeyError):
            self.ledger.get(self.receipt)


if __name__ == "__main__":
    unittest.main()
