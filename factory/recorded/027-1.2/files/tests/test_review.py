import json
import unittest
from pathlib import Path

from jidou_kit import review

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
INTAKE_CASES = CASES["intake"]


class ReviewTests(unittest.TestCase):
    # 機能ID: 0270211
    def test_register_review(self):
        store = {}
        rec = review.register_review(store, {"claim_id": "C1", "result": "認定", "amount": 15000})
        self.assertEqual(rec["result"], "認定")
        self.assertIsNotNone(review.drop_review(store, "C1"))

    # 機能ID: 0270213
    def test_missing_tax_info(self):
        self.assertEqual(review.missing_tax_info([{"id": "H2"}, {"id": "H1", "tax_registered": True}]),
                         ["H2"])

    # 機能ID: 0270214
    def test_assign_cert_number(self):
        store = {}
        number = review.assign_cert_number(store, "C1")
        self.assertTrue(number.startswith("CERT-"))
        self.assertEqual(store["C1"]["cert_number"], number)

    # 機能ID: 0270215
    def test_manual_cert_number(self):
        store = {}
        review.manual_cert_number(store, "C1", "X-1")
        with self.assertRaises(ValueError):
            review.manual_cert_number(store, "C2", "X-1")

    # 機能ID: 0270216
    def test_review_history(self):
        self.assertEqual(review.review_history({"C1": {"history": [{"result": "認定"}]}}, "C1"),
                         [{"result": "認定"}])

    # 機能ID: 0270217
    def test_review(self):
        for case in INTAKE_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(review.review(case["application"], case["as_of"]), case["expected"])

    # 機能ID: 0270218
    def test_income_warning(self):
        household = {"children": [{"id": "c1", "birth_date": "2023-03-10"}], "income": {"2022": 1},
                     "dependents": 0, "elderly_dependents": 0}
        self.assertFalse(review.income_warning(household, "2024-09-15")["warning"])
