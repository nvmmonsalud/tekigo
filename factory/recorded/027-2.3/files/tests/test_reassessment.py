import json
import unittest
from pathlib import Path

from jidou_kit import core, reassessment

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
AMOUNT_CASES = CASES["amount"]


class ReassessmentTests(unittest.TestCase):
    # 機能ID: 0270238
    def test_recalc(self):
        for case in AMOUNT_CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(reassessment.recalc(case["household"], case["as_of"]),
                                 core.amount(case["household"], case["as_of"]))
