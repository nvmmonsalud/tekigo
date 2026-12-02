import json
import unittest
from pathlib import Path

from jidou_kit import core, status_review

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
AMOUNT_CASES = CASES["amount"]


class StatusReviewTests(unittest.TestCase):
    # 機能ID: 0270280
    def test_auto_review(self):
        household = {"id": "H1", "children": [], "income": {"2023": 0}, "dependents": 0,
                     "elderly_dependents": 0}
        self.assertEqual(status_review.auto_review(household, "2024-09-15")["household"], "H1")

    # 機能ID: 0270281
    def test_changed_list(self):
        self.assertEqual(status_review.changed_list([{"id": "B", "changed": True}, {"id": "A"}]),
                         [{"id": "B", "changed": True}])

    # 機能ID: 0270282
    def test_higher_spouse_list(self):
        rows = [{"id": "A", "income": 1, "spouse_income": 2}, {"id": "B", "income": 2, "spouse_income": 1}]
        self.assertEqual(status_review.higher_spouse_list(rows), [rows[0]])

    # 機能ID: 0270283
    def test_bulk_review(self):
        household = {"id": "H1", "children": [], "income": {"2023": 0}, "dependents": 0,
                     "elderly_dependents": 0}
        self.assertEqual(status_review.bulk_review([{"id": "H1", "household": household}], "2024-09-15"),
                         [{"id": "H1", "amount": 0}])

    # 機能ID: 0270284
    def test_revoke_over_limit(self):
        for case in AMOUNT_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(status_review.revoke_over_limit(case["household"], case["as_of"]),
                                 core.amount(case["household"], case["as_of"]))
