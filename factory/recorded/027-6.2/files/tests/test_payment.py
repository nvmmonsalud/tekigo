import json
import unittest
from pathlib import Path

from jidou_kit import core, payment

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
AMOUNT_CASES = CASES["amount"]


class PaymentTests(unittest.TestCase):
    # 機能ID: 0270304
    def test_payment_amount(self):
        for case in AMOUNT_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(payment.payment_amount(case["household"], case["as_of"]),
                                 core.amount(case["household"], case["as_of"]))
