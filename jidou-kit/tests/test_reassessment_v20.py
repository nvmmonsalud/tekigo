"""Independent v2.0 boundary evidence; mapped tests never import the oracle.

Amounts below are hand-derived from params/jidouteate_law.json: pre-reform
third primary child 15000, post-reform third child 30000, other age-3+ child
10000, under-3 child 15000. A supported older sibling counts only after the
reform and through the fiscal-year end of age 22. Month judgments use day 1.
"""
import json
import unittest
from pathlib import Path

from jidou_kit import core, reassessment
from tests.test_reassessment import household, one


class V20BoundaryTest(unittest.TestCase):
    # 機能ID: 0270238
    def test_hand_derived_amount_cases_through_mapped_entrypoint(self):
        cases = json.loads((Path(__file__).with_name("law_cases.json")).read_text(encoding="utf-8"))
        for case in cases["amount_cases"]:
            with self.subTest(case=case["id"], why=case["why"]):
                actual = reassessment.revision_explain(case["household"], case["as_of"])
                self.assertEqual(actual["total"], case["expected"])

    # 機能ID: 0270238
    def test_supported_sibling_and_third_rate_switch_on_reform_day(self):
        # September: age-21 sibling excluded, age-18 child counted but unpaid,
        # age-7 child rank 2 => 10000. October: ranks 1,2,3 => 0+10000+30000.
        hh = household("REFORM", "2003-05-10", "2006-05-10", "2017-05-10")
        before = reassessment.revision_explain(hh, "2024-09-30")
        after = reassessment.revision_explain(hh, "2024-10-01")
        self.assertEqual((before["regime"], before["total"], before["children"]),
                         ("pre", 10000, [{"id": "c2", "rank": 1, "payable": False, "amount": 0},
                                         {"id": "c3", "rank": 2, "payable": True, "amount": 10000}]))
        self.assertEqual((after["regime"], after["total"], after["children"]),
                         ("post", 40000, [{"id": "c1", "rank": 1, "payable": False, "amount": 0},
                                          {"id": "c2", "rank": 2, "payable": True, "amount": 10000},
                                          {"id": "c3", "rank": 3, "payable": True, "amount": 30000}]))
        revision = one(hh, "2024-10")
        self.assertEqual((revision["total_before"], revision["total_after"], revision["difference"]),
                         (10000, 40000, 30000))
        # Unsupported 21-year-old cannot make the youngest third; age-18 child
        # remains an in-care child regardless of the older-sibling support flag.
        hh["children"][0]["supported"] = False
        hh["children"][1]["supported"] = False
        self.assertEqual(reassessment.revision_explain(hh, "2024-10-01")["total"], 20000)

    # 機能ID: 0270238
    def test_april_first_vs_second_birthdays_at_sibling_age_limit(self):
        # Apr 1 birthday reaches 22 on Mar 31; Apr 2 reaches it on Apr 1,
        # so its counting window lasts one additional fiscal year.
        for birth, end in (("2003-04-01", "2025-04"), ("2003-04-02", "2026-04")):
            with self.subTest(birth=birth):
                hh = household("FY", birth, "2012-05-10", "2017-05-10")
                self.assertEqual(reassessment.revision_explain(hh, "2025-03-31")["total"], 40000)
                self.assertEqual(reassessment.revision_explain(hh, "2025-04-01")["total"],
                                 20000 if end == "2025-04" else 40000)
                rec = one(hh, end)
                self.assertEqual((rec["total_before"], rec["total_after"], rec["difference"]),
                                 (40000, 20000, -20000))
                self.assertIn("birth_order", rec["reasons"])

    # 機能ID: 0270238
    def test_leap_day_and_first_day_age_arrival(self):
        # Feb 29 reaches age 3 on Feb 28 in a non-leap year: March switches.
        leap = household("LEAP", "2020-02-29")
        self.assertIsNone(one(leap, "2023-02"))
        rec = one(leap, "2023-03")
        self.assertEqual((rec["total_before"], rec["total_after"]), (15000, 10000))
        # Birthday Nov 2 reaches age 3 on Nov 1: that month's rate stays
        # under-3, whereas a Nov 1 birthday switches in November itself.
        for birth, switch in (("2021-11-01", "2024-11"), ("2021-11-02", "2024-12")):
            with self.subTest(birth=birth):
                hh = household("DAY1", birth)
                self.assertEqual(reassessment.revision_explain(hh, "2024-11-01")["total"],
                                 10000 if switch == "2024-11" else 15000)
                rec = one(hh, switch)
                self.assertEqual((rec["total_before"], rec["total_after"]), (15000, 10000))

    def test_first_verified_amount_month_and_earlier_refusal(self):
        hh = household("DOMAIN", "2017-05-10")
        with self.assertRaises(core.OutOfDomain):
            reassessment.revision_explain(hh, "2022-09-30")
        self.assertEqual(reassessment.revision_explain(hh, "2022-10-01")["total"], 10000)
        # Batch revision needs a preceding month, so October cannot be proved.
        with self.assertRaises(core.OutOfDomain):
            reassessment.batch_revise([hh], "2022-10")
        self.assertEqual(reassessment.batch_revise([hh], "2022-11")["revised"], 0)
