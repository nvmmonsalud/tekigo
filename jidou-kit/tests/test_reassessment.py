"""Tests for 2.3 額改定要件審査 (jidou_kit.reassessment). Offline, stdlib only, synthetic data only.

Cited tests use hand-derived expectations only (worked out below from law.json: ages reached the day before the
birthday, months judged on their 1st, birth order oldest first). They call the module through attribute lookup
(`reassessment.batch_revise`, which calls `reassessment.revision_explain`), never a bound import, so a broken
per-month rule changes what they see. Every date keeps the previous month inside the verified domain (>= 2022-10).

`OracleAgreementTest` compares with the reference oracle when the repository's `oracle` package is importable; it
is deliberately left out of mapping.json (the prover denies `oracle` imports inside the SUT).
"""
import copy
import sys
import unittest
from pathlib import Path

from jidou_kit import reassessment

HERE = Path(__file__).resolve().parent


def household(hid, *births, supported=True):
    """Synthetic household under the income limit; every child in care (and supported, for the 兄姉等 rule)."""
    return {"id": hid, "children": [{"id": "c%d" % i, "birth_date": b, "supported": supported}
                                    for i, b in enumerate(births, 1)],
            "income": {str(y): 3000000 for y in range(2020, 2027)}, "dependents": len(births),
            "elderly_dependents": 0, "claimant": {"employee": False, "jan1_resident_here": {}}}


def one(hh, month):
    """The single household's revision for month, or None (no exception if there is none)."""
    out = reassessment.batch_revise([hh], month)
    return out["revisions"][0] if out["revisions"] else None


def brief(rec):
    """(total_before, total_after, reasons, [(id, amount_before, amount_after, reasons)]) or None."""
    if rec is None:
        return None
    return (rec["total_before"], rec["total_after"], rec["reasons"],
            [(c["id"], c["amount_before"], c["amount_after"], c["reasons"]) for c in rec["children"]])


class AgeArrivalTest(unittest.TestCase):
    # 機能ID: 0270238
    def test_three_year_switch_counts_from_the_first_of_month(self):
        """Born 2021-11-01: age 3 is reached 2024-10-31, so November is already the age_3_plus rate (15000 -> 10000).
        Born 2021-11-15: age 3 is reached 2024-11-14; November stays 15000 and the revision is in December."""
        born_1st = household("H01", "2021-11-01")
        born_15th = household("H02", "2021-11-15")
        self.assertEqual(brief(one(born_1st, "2024-11")), (15000, 10000, ["age_reached"],
                                                           [("c1", 15000, 10000, ["age_reached"])]))
        self.assertIsNone(one(born_1st, "2024-12"))
        self.assertIsNone(one(born_15th, "2024-11"))
        self.assertEqual(brief(one(born_15th, "2024-12")), (15000, 10000, ["age_reached"],
                                                            [("c1", 15000, 10000, ["age_reached"])]))

    # 機能ID: 0270238
    def test_pre_reform_primary_end_and_payable_end(self):
        """Pre-reform, April 2023: the 3rd child (born 2010-05-10, age 12 reached 2022-05-09, FY end 2023-03-31)
        moves from age_3_to_primary_end_third_plus 15000 to lower_secondary 10000: 35000 -> 30000.
        April 2024: the eldest (born 2008-05-10, age 15 FY end 2024-03-31) stops being payable: 10000 -> 0."""
        hh = household("H03", "2008-05-10", "2009-05-10", "2010-05-10")
        self.assertEqual(brief(one(hh, "2023-04")), (35000, 30000, ["age_reached"],
                                                     [("c3", 15000, 10000, ["age_reached"])]))
        rec = one(household("H04", "2008-05-10"), "2024-04-15")
        self.assertEqual(brief(rec), (10000, 0, ["age_reached"], [("c1", 10000, 0, ["age_reached"])]))
        self.assertEqual(rec and rec["direction"], "decrease")


class BirthOrderTest(unittest.TestCase):
    # 機能ID: 0270238
    def test_eldest_leaving_moves_the_third_child_up_pre_reform(self):
        """Pre-reform: the eldest (born 2005-06-10) is a 児童 through 2024-03-31 (FY end of 18), not payable, but still
        rank 1. In April 2024 they leave the count: the 3rd child (15000) becomes the 2nd (10000). 25000 -> 20000."""
        hh = household("H05", "2005-06-10", "2012-05-10", "2017-05-10")
        rec = one(hh, "2024-04")
        self.assertEqual(brief(rec), (25000, 20000, ["age_reached", "birth_order"],
                                      [("c2", 10000, 10000, ["birth_order"]),
                                       ("c3", 15000, 10000, ["birth_order"]),
                                       ("c1", 0, 0, ["age_reached"])]))
        self.assertEqual(rec and [(c["id"], c["before"]["rank"], c["after"] and c["after"]["rank"])
                                  for c in rec["children"]], [("c2", 2, 1), ("c3", 3, 2), ("c1", 1, None)])

    # 機能ID: 0270238
    def test_supported_older_sibling_leaving_at_22_post_reform(self):
        """Post-reform: a supported 兄姉等 born 2002-06-10 counts through 2025-03-31 (FY end of 22), not payable. In
        April 2025 they leave: the 3rd child (third_plus 30000) becomes the 2nd (age_3_plus 10000). 40000 -> 20000."""
        hh = household("H06", "2002-06-10", "2012-05-10", "2017-05-10")
        self.assertIsNone(one(hh, "2025-03"))
        self.assertEqual(brief(one(hh, "2025-04")), (40000, 20000, ["age_reached", "birth_order"],
                                                     [("c2", 10000, 10000, ["birth_order"]),
                                                      ("c3", 30000, 10000, ["birth_order"]),
                                                      ("c1", 0, 0, ["age_reached"])]))

    # 機能ID: 0270238
    def test_a_birth_never_shifts_the_older_childrens_order(self):
        """Post-reform: a 3rd child born 2024-12-05 counts from January 2025 as rank 3 (third_plus 30000); the two older
        children keep rank 1 and 2 and their 10000. Only the newborn appears in the revision."""
        hh = household("H07", "2012-05-10", "2017-05-10", "2024-12-05")
        self.assertIsNone(one(hh, "2024-12"))
        self.assertEqual(brief(one(hh, "2025-01")), (20000, 50000, ["birth"], [("c3", 0, 30000, ["birth"])]))


class BatchTest(unittest.TestCase):
    # 機能ID: 0270238
    def test_batch_lists_only_revised_households_and_keeps_inputs(self):
        """2024-11 over four households: the 1st-born 3-year-old decreases (15000 -> 10000), a newborn (2024-10-20)
        increases (0 -> 15000, rank 2, under 3), and the 15th-born 3-year-old and a stable household are unchanged."""
        households = [household("B1", "2021-11-01"), household("B2", "2021-11-15"),
                      household("B3", "2017-05-10", "2024-10-20"), household("B4", "2012-05-10", "2017-05-10")]
        snapshot = copy.deepcopy(households)
        out = reassessment.batch_revise(households, "2024-11-01")
        self.assertEqual(households, snapshot)
        self.assertEqual((out["month"], out["processed"], out["revised"], out["increase"], out["decrease"]),
                         ("2024-11", 4, 2, 1, 1))
        self.assertEqual([(r["household_id"], r["difference"], r["reasons"]) for r in out["revisions"]],
                         [("B1", -5000, ["age_reached"]), ("B3", 15000, ["birth"])])

    # 機能ID: 0270238
    def test_period_batch_across_the_reform(self):
        """September-December 2024. October (reform): the 3-child household's 3rd child goes from 15000 (pre-reform
        age_3_to_primary_end_third_plus) to third_plus 30000: 35000 -> 50000, 制度改正 only (not 所得判定, though the
        income limit ends too). November: the 1st-born 3-year-old switches. December: nothing changes."""
        households = [household("P1", "2021-11-01"), household("P2", "2010-07-01", "2015-08-20", "2017-05-10")]
        runs = reassessment.batch_revise_period(households, "2024-09", "2024-12")
        self.assertEqual([r["month"] for r in runs], ["2024-09", "2024-10", "2024-11", "2024-12"])
        self.assertEqual([[(x["household_id"], x["total_before"], x["total_after"], x["reason_labels"])
                           for x in r["revisions"]] for r in runs],
                         [[], [("P2", 35000, 50000, ["制度改正"])], [("P1", 15000, 10000, ["年齢到達"])], []])


class InputTest(unittest.TestCase):
    def test_rejects_bad_batches(self):
        with self.assertRaises(ValueError):
            reassessment.batch_revise([household("D"), household("D")], "2024-11")
        with self.assertRaises(ValueError):
            reassessment.batch_revise({"id": "D"}, "2024-11")
        with self.assertRaises(ValueError):
            reassessment.batch_revise_period([household("D")], "2024-12", "2024-11")

    def test_out_of_domain_previous_month(self):
        from jidou_kit import core
        with self.assertRaises(core.OutOfDomain):
            reassessment.batch_revise([household("D", "2017-05-10")], "2022-10")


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
    """Code vs the reference oracle on generated households, months on both sides of every effective date."""
    MONTHS = ["2022-11", "2023-03", "2023-04", "2023-12", "2024-01", "2024-04", "2024-05", "2024-09", "2024-10",
              "2024-11", "2025-03", "2025-04", "2026-04"]

    def setUp(self):
        self.oracle = _oracle()
        if self.oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")
        self.households = self.oracle.generate_households(80, seed=20241001)

    def test_month_judgment_agrees_with_oracle(self):
        n = 0
        for h in self.households:
            for m in self.MONTHS:
                for day in ("-01", "-15"):
                    n += 1
                    self.assertEqual(reassessment.revision_explain(h, m + day), self.oracle.explain(h, m + day),
                                     (h["id"], m))
        self.assertGreater(n, 2000)

    def test_exact_effective_date_boundaries_agree_with_oracle(self):
        # The 1902 age-law boundary is outside the amount oracle's domain.
        # The 2022 start has no comparable earlier amount table: refusal is expected.
        from jidou_kit import core
        for h in self.households:
            for d in ("1902-12-21", "1902-12-22", "2022-09-30"):
                with self.subTest(household=h["id"], date=d):
                    with self.assertRaises(core.OutOfDomain):
                        reassessment.revision_explain(h, d)
                    with self.assertRaises(self.oracle.OutOfDomain):
                        self.oracle.explain(h, d)
            for d in ("2022-10-01", "2022-10-02", "2024-09-30", "2024-10-01", "2024-10-02"):
                with self.subTest(household=h["id"], date=d):
                    self.assertEqual(reassessment.revision_explain(h, d), self.oracle.explain(h, d))

    def test_batch_totals_agree_with_oracle(self):
        revised = 0
        for m in self.MONTHS:
            out = reassessment.batch_revise(self.households, m)
            by_id = {r["household_id"]: r for r in out["revisions"]}
            revised += len(by_id)
            prev = reassessment._previous_first(reassessment._month_first(m)).isoformat()
            for h in self.households:
                before, after = self.oracle.monthly_amount(h, prev), self.oracle.monthly_amount(h, m + "-01")
                if before != after:
                    self.assertIn(h["id"], by_id, (h["id"], m))
                if h["id"] in by_id:
                    self.assertEqual((by_id[h["id"]]["total_before"], by_id[h["id"]]["total_after"]),
                                     (before, after), (h["id"], m))
        self.assertGreater(revised, 20)


if __name__ == "__main__":
    unittest.main()
