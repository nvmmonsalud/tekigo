import unittest
import intake
import json
from pathlib import Path

# Frozen hand-derived TK-2 tables, not executable oracle code.
CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
AMOUNT_CASES, INTAKE_CASES = CASES["amount"], CASES["intake"]


class IntakeTests(unittest.TestCase):
    # 機能ID: 0270201
    def test_amount(self):
        for case in AMOUNT_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.amount(case["household"], case["as_of"]), case["expected"])

    # 機能ID: 0270203
    def test_hold(self):
        for case in INTAKE_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.hold(case["application"], case["as_of"]), case["expected"])

    # 機能ID: 0270217
    def test_review(self):
        for case in INTAKE_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.review(case["application"], case["as_of"]), case["expected"])

    # 機能ID: 0270410
    def test_documents(self):
        for case in INTAKE_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(intake.documents(case["application"]["household"], case["as_of"]),
                                 case["required"])

    # 機能ID: 0270205
    def test_hold_list(self):
        self.assertEqual(intake.hold_list([{"status": "accept"}, {"status": "hold"}]), [{"status": "hold"}])

    # 機能ID: 0270206
    def test_notice(self):
        self.assertEqual(intake.missing_notice({"missing": ["ninteiseikyusho"]}),
                         {"missing": ["ninteiseikyusho"]})

    # 機能ID: 0270208
    def test_reminders(self):
        self.assertEqual(intake.reminder_count({"reminders": ["first", "second"]}), 2)
