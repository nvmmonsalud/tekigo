import json
import unittest
from pathlib import Path

from jidou_kit import intake

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
AMOUNT_CASES, INTAKE_CASES = CASES["amount"], CASES["intake"]


def claim():
    return {"id": "C001", "claimant": "synthetic-claimant", "incident_date": "2024-04-01",
            "submitted_date": "2024-04-10"}


class IntakeTests(unittest.TestCase):
    # 機能ID: 0270195
    def test_export_claim_form(self):
        form = intake.export_claim_form({"children": [{"id": "c2"}, {"id": "c1"}]}, "2024-04-10")
        self.assertEqual(form["children"], ["c1", "c2"])

    # 機能ID: 0270196
    def test_register_claim(self):
        store = {}
        rec = intake.register_claim(store, claim())
        self.assertEqual(store["C001"]["status"], "受付")
        self.assertEqual(rec["id"], "C001")

    # 機能ID: 0270197
    def test_list_claimants(self):
        self.assertEqual(intake.list_claimants({"C002": {"id": "C002", "claimant": "b"},
                                                "C001": {"id": "C001", "claimant": "a"}}),
                         [{"id": "C001", "claimant": "a"}, {"id": "C002", "claimant": "b"}])

    # 機能ID: 0270198
    def test_claim_statuses(self):
        self.assertEqual(intake.claim_statuses({"C001": {"id": "C001", "status": "受付"}}),
                         [{"id": "C001", "status": "受付"}])

    # 機能ID: 0270199
    def test_special_15day(self):
        self.assertTrue(intake.special_15day(claim()))
        self.assertFalse(intake.special_15day({**claim(), "submitted_date": "2024-05-01"}))

    # 機能ID: 0270200
    def test_backdate_claim(self):
        rec = intake.backdate_claim(claim(), "2024-03-01", "2024-04-10")
        self.assertEqual(rec["incident_date"], "2024-03-01")
        with self.assertRaises(ValueError):
            intake.backdate_claim(claim(), "2024-04-10", "2024-04-01")

    # 機能ID: 0270201
    def test_amount(self):
        for case in AMOUNT_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.amount(case["household"], case["as_of"]), case["expected"])

    # 機能ID: 0270202
    def test_ingest_online(self):
        self.assertEqual(intake.ingest_online({"household": {"id": "H1"}, "documents": ["b", "a"]}),
                         {"household": {"id": "H1"}, "submitted": ["a", "b"]})

    # 機能ID: 0270203
    def test_hold(self):
        for case in INTAKE_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.hold(case["application"], case["as_of"]), case["expected"])

    # 機能ID: 0270204
    def test_hold_notice(self):
        self.assertEqual(intake.hold_notice({"missing": ["b", "a"]})["missing"], ["a", "b"])

    # 機能ID: 0270205
    def test_hold_list(self):
        self.assertEqual(intake.hold_list([{"status": "accept"}, {"status": "hold"}]),
                         [{"status": "hold"}])

    # 機能ID: 0270206
    def test_missing_notice(self):
        self.assertEqual(intake.missing_notice({"missing": ["ninteiseikyusho"]}),
                         {"title": "不足書類等の提出について", "missing": ["ninteiseikyusho"]})

    # 機能ID: 0270207
    def test_repeat_notice(self):
        self.assertEqual(intake.repeat_notice({"missing": []})["reminders"],
                         ["不足書類等の提出について"])

    # 機能ID: 0270208
    def test_reminder_count(self):
        self.assertEqual(intake.reminder_count({"reminders": ["first", "second"]}), 2)

    # 機能ID: 0270209
    def test_hold_info(self):
        info = intake.hold_info({"hold_date": "2024-04-11", "reason": "不備", "missing": ["a"]})
        self.assertEqual(info["missing"], ["a"])
        self.assertEqual(info["reason"], "不備")

    # 機能ID: 0270210
    def test_withdraw_claim(self):
        store = {"C001": {"id": "C001", "status": "受付"}}
        self.assertEqual(intake.withdraw_claim(store, "C001", "申請者都合")["status"], "取下げ")

    # 機能ID: 0270365
    def test_transfer_out_info(self):
        self.assertEqual(intake.transfer_out_info({"id": "T1", "transfer_out_no": "N1",
                                                   "previous_city": "A", "moved_on": "2024-03-01"}),
                         {"transfer_out_no": "N1", "previous_city": "A", "moved_on": "2024-03-01"})

    # 機能ID: 0270368
    def test_search_transfer(self):
        rows = [{"id": "2", "city": "B"}, {"id": "1", "city": "A"}]
        self.assertEqual(intake.search_transfer(rows, "city", "A"), [{"id": "1", "city": "A"}])

    # 機能ID: 0270369
    def test_print_transfer_section(self):
        self.assertIn("N1", intake.print_transfer_section({"id": "T1", "transfer_out_no": "N1"}))

    # 機能ID: 0270370
    def test_accept_cancel(self):
        self.assertEqual(intake.accept_cancel({"id": "T1"}, "R-1")["receipt_no"], "R-1")
