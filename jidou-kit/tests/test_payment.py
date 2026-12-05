"""Tests for 6.2 支払額算定 (jidou_kit.payment). Offline, stdlib only, synthetic data only.

Tests cited in mapping.json use hand-derived expectations only (`law_cases.json` from TK-2's oracle/cases.py, and
the payment-period cases below, worked out from the law.json values). They call `payment.explain`, directly or
through `payment_amount` / `PaymentLedger`. `OracleAgreementTest` compares the code with the reference oracle on
generated households when the repository's `oracle` package is importable, and is not cited.

Hand derivations (law.json, values in force on each month's 1st):
- H3 = children born 2010-07-01, 2015-08-20, 2017-05-10; income 3,000,000 (under every limit).
  Pre-reform, Feb-Sep 2024: c1 中学生 10,000 + c2 primary 10,000 + c3 primary and 3rd 15,000 = 35,000 a month.
  Post-reform, Oct 2024 onward: 10,000 + 10,000 + 3rd child 30,000 = 50,000 a month.
- TK = children born 2010-07-01, 2017-05-10; 2 dependents; income 7,500,000 every year.
  Pre-reform limit 6,220,000 + 2 x 380,000 = 6,980,000 <= 7,500,000 < upper limit 8,580,000 + 760,000 = 9,340,000:
  特例給付 5,000 x 2 = 10,000 a month. Post-reform there is no income limit: 10,000 + 10,000 = 20,000 a month.
- Periods (法第8条第4項, 「それぞれの前月までの分」): 2024-06 pays Feb-May, 2024-10 pays Jun-Sep (previous payment
  month June under the old [2, 6, 10]), 2024-12 pays Oct-Nov, 2025-02 pays Dec-Jan.
"""
import json
import sys
import unittest
from pathlib import Path

from jidou_kit import core, payment

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "law_cases.json").read_text(encoding="utf-8"))


def household(births, income=3000000, dependents=None):
    return {"id": "P01", "children": [{"id": "c%d" % i, "birth_date": b} for i, b in enumerate(births, 1)],
            "income": {str(y): income for y in range(2020, 2027)},
            "dependents": len(births) if dependents is None else dependents,
            "elderly_dependents": 0, "claimant": {"employee": False, "jan1_resident_here": {}}}


H3 = ["2010-07-01", "2015-08-20", "2017-05-10"]
TK = ["2010-07-01", "2017-05-10"]


class MonthlyAmountTest(unittest.TestCase):
    # 機能ID: 0270304
    def test_effective_day_amounts_and_tokurei(self):
        """Hand derivation above: H3 = 35,000 -> 50,000; TK = 10,000 -> 20,000."""
        for day, amounts, status, tokurei_amounts in [
                ("2022-10-01", [10000, 10000, 15000], "tokurei", [5000, 5000]),
                ("2022-10-02", [10000, 10000, 15000], "tokurei", [5000, 5000]),
                ("2024-09-30", [10000, 10000, 15000], "tokurei", [5000, 5000]),
                ("2024-10-01", [10000, 10000, 30000], "none", [10000, 10000]),
                ("2024-10-02", [10000, 10000, 30000], "none", [10000, 10000])]:
            with self.subTest(day=day):
                self.assertEqual([r["amount"] for r in payment.explain(household(H3), day)["children"]], amounts)
                self.assertEqual(payment.monthly_amount(household(H3), day), sum(amounts))
                tk = payment.explain(household(TK, income=7500000, dependents=2), day)
                self.assertEqual(tk["income_status"], status)
                self.assertEqual([r["amount"] for r in tk["children"]], tokurei_amounts)
                self.assertEqual(tk["total"], sum(tokurei_amounts))

    # 機能ID: 0270304
    def test_day_before_verified_domain_is_rejected(self):
        for entrypoint in (payment.explain, payment.monthly_amount):
            with self.subTest(entrypoint=entrypoint.__name__):
                with self.assertRaises(core.OutOfDomain):
                    entrypoint(household(H3), "2022-09-30")
        with self.assertRaises(core.OutOfDomain):
            payment.payment_months("2022-09-30")

    # 機能ID: 0270304
    def test_hand_derived_monthly_amounts(self):
        """62 hand-derived households on both sides of 2024-10-01 (age bands, order, siblings, 特例給付)."""
        wrong = [(c["id"], payment.explain(c["household"], c["as_of"])["total"], c["expected"])
                 for c in CASES["amount_cases"]
                 if payment.explain(c["household"], c["as_of"])["total"] != c["expected"]]
        self.assertEqual(wrong, [])

    # 機能ID: 0270304
    def test_per_child_amounts_by_order_and_regime(self):
        h = household(H3)
        before = payment.explain(h, "2024-09-15")
        after = payment.explain(h, "2024-10-15")
        self.assertEqual([(r["rank"], r["amount"]) for r in before["children"]], [(1, 10000), (2, 10000), (3, 15000)])
        self.assertEqual([(r["rank"], r["amount"]) for r in after["children"]], [(1, 10000), (2, 10000), (3, 30000)])
        self.assertEqual((before["regime"], after["regime"]), ("pre", "post"))
        self.assertEqual(payment.monthly_amount(h, "2024-10-15"), 50000)

    # 機能ID: 0270304
    def test_tokurei_kyufu_per_child_before_reform(self):
        h = household(TK, income=7500000, dependents=2)
        before = payment.explain(h, "2024-09-15")
        self.assertEqual(before["income_status"], "tokurei")
        self.assertEqual([r["amount"] for r in before["children"]], [5000, 5000])
        after = payment.explain(h, "2024-10-15")
        self.assertEqual((after["income_status"], after["total"]), ("none", 20000))


class PaymentPeriodTest(unittest.TestCase):
    # 機能ID: 0270304
    def test_effective_day_payment_schedule_and_amount(self):
        """Schedule and amount switch together on October 1, never September 30."""
        for day, months, total in [
                ("2022-10-01", [2, 6, 10], 35000),
                ("2022-10-02", [2, 6, 10], 35000),
                ("2024-09-30", [2, 6, 10], 35000),
                ("2024-10-01", [2, 4, 6, 8, 10, 12], 50000),
                ("2024-10-02", [2, 4, 6, 8, 10, 12], 50000)]:
            with self.subTest(day=day):
                self.assertEqual(payment.explain(household(H3), day)["total"], total)
                self.assertEqual(payment.payment_months(day), months)

    # 機能ID: 0270304
    def test_payment_months_switch_at_reform(self):
        """Hand cases M01-M03 (oracle/cases.py PAYMENT_CASES) and the periods each payment covers."""
        self.assertEqual(payment.payment_months("2024-09-15"), [2, 6, 10])
        self.assertEqual(payment.payment_months("2024-10-15"), [2, 4, 6, 8, 10, 12])
        self.assertEqual(payment.payment_months("2023-02-01"), [2, 6, 10])
        self.assertEqual(payment.payment_period("2023-02"), ["2022-10", "2022-11", "2022-12", "2023-01"])
        self.assertEqual(payment.payment_period("2024-06"), ["2024-02", "2024-03", "2024-04", "2024-05"])
        self.assertEqual(payment.payment_period("2024-10"), ["2024-06", "2024-07", "2024-08", "2024-09"])
        self.assertEqual(payment.payment_period("2024-12"), ["2024-10", "2024-11"])
        self.assertEqual(payment.payment_period("2025-02"), ["2024-12", "2025-01"])
        self.assertEqual(payment.payment_period("2025-08-10"), ["2025-06", "2025-07"])

    # 機能ID: 0270304
    def test_not_a_payment_month(self):
        with self.assertRaises(ValueError):
            payment.payment_period("2024-08")  # August is not a payment month before the reform
        with self.assertRaises(ValueError):
            payment.payment_period("2025-03")

    # 機能ID: 0270304
    def test_out_of_domain_before_first_verified_entry(self):
        with self.assertRaises(core.OutOfDomain):  # the 2022-10 payment covers June-September 2022
            payment.payment_amount(household(H3), "2022-10")


class PaymentAmountTest(unittest.TestCase):
    # 機能ID: 0270304
    def test_payment_amount_across_the_reform(self):
        h = household(H3)
        june = payment.payment_amount(h, "2024-06")
        self.assertEqual([r["total"] for r in june["months"]], [35000] * 4)
        self.assertEqual(june["total"], 140000)
        october = payment.payment_amount(h, "2024-10")
        self.assertEqual([r["month"] for r in october["months"]], ["2024-06", "2024-07", "2024-08", "2024-09"])
        self.assertEqual(october["total"], 4 * 35000)
        december = payment.payment_amount(h, "2024-12")
        self.assertEqual((december["payment_month"], december["total"]), ("2024-12", 2 * 50000))
        self.assertEqual(payment.payment_amount(h, "2025-02")["total"], 2 * 50000)

    # 機能ID: 0270304
    def test_tokurei_payment_before_reform(self):
        h = household(TK, income=7500000, dependents=2)
        february = payment.payment_amount(h, "2024-02")  # Oct 2023 - Jan 2024, all judged on 2022 income
        self.assertEqual([r["income_status"] for r in february["months"]], ["tokurei"] * 4)
        self.assertEqual(february["total"], 4 * 2 * 5000)
        self.assertEqual(payment.payment_amount(h, "2024-10")["total"], 4 * 2 * 5000)
        self.assertEqual(payment.payment_amount(h, "2024-12")["total"], 2 * 20000)


class PaymentLedgerTest(unittest.TestCase):
    # 機能ID: 0270304
    def test_register_and_inquire(self):
        ledger = payment.PaymentLedger()
        record = ledger.register("SYN202412010001", household(H3), "2024-12", "2024-12-01")
        self.assertEqual(record["months"], [{"month": "2024-10", "total": 50000}, {"month": "2024-11", "total": 50000}])
        self.assertEqual(record["total"], 100000)
        self.assertEqual(ledger.inquire("SYN202412010001", "2024-12"), record)
        ledger.register("SYN202412010001", household(H3), "2024-10", "2024-10-01")
        self.assertEqual([(r["payment_month"], r["total"]) for r in ledger.inquire("SYN202412010001")],
                         [("2024-10", 140000), ("2024-12", 100000)])
        with self.assertRaises(KeyError):
            ledger.inquire("SYN202412010001", "2025-02")

    # 機能ID: 0270304
    def test_recalculation_keeps_history(self):
        ledger = payment.PaymentLedger()
        ledger.register("SYN202412010002", household(H3), "2024-12", "2024-12-01")
        grown = household(H3 + ["2024-09-10"])  # 4th child: counted from October, 4th in order -> 30,000
        with self.assertRaises(ValueError):
            ledger.register("SYN202412010002", grown, "2024-12", "2024-12-05")
        record = ledger.register("SYN202412010002", grown, "2024-12", "2024-12-05", recalculate=True)
        self.assertEqual(record["total"], 2 * (10000 + 10000 + 30000 + 30000))
        self.assertEqual(record["history"], [{"registered_on": "2024-12-01", "total": 100000}])


def _oracle():
    root = str(HERE.parents[1])
    if root not in sys.path:
        sys.path.append(root)
    try:
        from oracle import jidouteate
    except ImportError:
        return None
    return jidouteate


class OracleAgreementTest(unittest.TestCase):
    """Code vs the reference oracle on generated households, both sides of every effective date (in domain)."""
    DATES = ["2022-09-30", "2022-10-01", "2022-10-02", "2023-01-31", "2023-05-31", "2023-06-01", "2024-02-01", "2024-05-31", "2024-06-01",
             "2024-09-01", "2024-09-30", "2024-10-01", "2024-10-02", "2024-10-31", "2024-12-01", "2025-03-31", "2025-04-01",
             "2026-12-31"]
    PAYMENTS = ["2023-02", "2023-06", "2023-10", "2024-02", "2024-06", "2024-10", "2024-12", "2025-02", "2025-04",
                "2025-06", "2026-10", "2026-12"]

    def setUp(self):
        self.oracle = _oracle()
        if self.oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")
        self.households = self.oracle.generate_households(60, seed=20241001)

    # 機能ID: 0270304
    def test_explain_agrees_with_oracle(self):
        n = 0
        for h in self.households:
            for d in self.DATES:
                try:
                    expected = self.oracle.explain(h, d)
                except self.oracle.OutOfDomain:
                    with self.assertRaises(core.OutOfDomain):
                        payment.explain(h, d)
                    continue
                n += 1
                self.assertEqual(payment.explain(h, d), expected, (h["id"], d))
                self.assertEqual(payment.monthly_amount(h, d), self.oracle.monthly_amount(h, d), (h["id"], d))
        self.assertGreater(n, 500)

    # 機能ID: 0270304
    def test_payment_months_agree_with_oracle(self):
        for d in self.DATES[1:]:
            self.assertEqual(payment.payment_months(d), self.oracle.payment_months(d), d)

    # 機能ID: 0270304
    def test_payment_amount_is_the_sum_of_oracle_months(self):
        """Per-month amounts agree with the oracle; the period rule itself is this module's (see payment.py)."""
        for h in self.households:
            for p in self.PAYMENTS:
                got = payment.payment_amount(h, p)
                months = payment.payment_period(p)
                self.assertEqual(got["total"], sum(self.oracle.monthly_amount(h, m + "-01") for m in months),
                                 (h["id"], p))


if __name__ == "__main__":
    unittest.main()
