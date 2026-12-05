"""Tests for 2.5 第三子加算 (jidou_kit.third_child). Offline, stdlib only, synthetic data only.

Cited tests use hand-derived cases (expectations worked out from law.json below, each with its reasoning) and call
the mapped entrypoints through the module, so the prover's sabotage reaches them. `OracleAgreementTest` additionally
compares the entrypoints with the reference oracle on generated households when the repository's `oracle` package is
importable; it is deliberately left out of mapping.json.

Hand derivation conventions (law.json): month M is judged on its 1st; age N is reached the day before the Nth birthday;
the cap is N歳に達する日以後の最初の3月31日. Post-reform (2024-10-01) table: 3歳以上 10,000, 第3子以降 30,000; pre-reform:
小学校修了前 10,000 (第3子以降 15,000), 中学生 10,000. Income 3,000,000 is under every pre-reform limit.
"""
import sys
import unittest
from pathlib import Path

from jidou_kit import core, third_child

HERE = Path(__file__).resolve().parent


def household(hid, *children, employee=False):
    kids = []
    for i, spec in enumerate(children, 1):
        birth, extra = (spec, {}) if isinstance(spec, str) else spec
        kids.append(dict({"id": "c%d" % i, "birth_date": birth}, **extra))
    return {"id": hid, "children": kids, "income": {str(y): 3000000 for y in range(2020, 2027)},
            "dependents": len(kids), "elderly_dependents": 0,
            "claimant": {"employee": employee, "jan1_resident_here": {}}}


SUPPORTED = {"supported": True}
FIELDS = {"occupation": "大学生", "school": "synthetic-university-01", "expected_graduation": "2027-03",
          "kango_soto": True, "seikeihi_futan": True}

BASE = ["ninteiseikyusho"]
WITH_K = ["kakuninsho", "ninteiseikyusho"]

# 0270410 hand-derived 確認書 cases: (why, household, as_of, expected documents)
# S19 born 2005-06-10: reaches 18 on 2023-06-09 -> FY end 18 = 2024-03-31; reaches 19 on 2024-06-09; FY end 22 = 2028-03-31.
# S18 born 2006-05-10: reaches 18 on 2024-05-09 -> FY end 18 = 2025-03-31; reaches 19 on 2025-05-09.
# S22 born 2002-06-10: reaches 22 on 2024-06-09 -> FY end 22 = 2025-03-31.
# The younger child born 2012-05-10 is a 児童 in care throughout.
KAKUNINSHO_CASES = [
    ("pre-reform: no 確認書 in the 2023-12-04 list, even for a supported 19-year-old",
     household("K1", ("2005-06-10", SUPPORTED), "2012-05-10"), "2024-09-30", BASE),
    ("first post-reform day: supported 19-year-old alongside a 児童 in care -> 確認書",
     household("K1", ("2005-06-10", SUPPORTED), "2012-05-10"), "2024-10-01", WITH_K),
    ("supported 18-year-old just past the FY end of 18 (not yet 19) -> 確認書",
     household("K2", ("2006-05-10", SUPPORTED), "2012-05-10"), "2025-04-15", WITH_K),
    ("same 18-year-old on 2025-03-31 is still a 児童: no 確認書",
     household("K2", ("2006-05-10", SUPPORTED), "2012-05-10"), "2025-03-31", BASE),
    ("unsupported 19-year-old is not counted: no 確認書",
     household("K3", ("2005-06-10", {"supported": False}), "2012-05-10"), "2024-10-01", BASE),
    ("supported sibling living apart (in_care false) still counts: 確認書",
     household("K4", ("2005-06-10", {"supported": True, "in_care": False}), "2012-05-10"), "2024-10-01", WITH_K),
    ("supported 22-year-old on the FY end of 22 (2025-03-31): still counted -> 確認書",
     household("K5", ("2002-06-10", SUPPORTED), "2012-05-10"), "2025-03-31", WITH_K),
    ("the day after the FY end of 22: no longer counted, no 確認書",
     household("K5", ("2002-06-10", SUPPORTED), "2012-05-10"), "2025-04-01", BASE),
    ("no 児童 in care: a supported sibling alone needs no 確認書",
     household("K6", ("2005-06-10", SUPPORTED), ("2012-05-10", {"in_care": False})), "2024-10-01", BASE),
]


class KakuninshoDocumentTest(unittest.TestCase):
    # 機能ID: 0270410
    def test_hand_derived_kakuninsho_cases(self):
        wrong = [(why, d, third_child.required_documents(h, d), exp) for why, h, d, exp in KAKUNINSHO_CASES
                 if third_child.required_documents(h, d) != exp]
        self.assertEqual(wrong, [])

    # 機能ID: 0270410
    def test_employee_and_kakuninsho_together(self):
        h = household("K7", ("2005-06-10", SUPPORTED), "2012-05-10", employee=True)
        self.assertEqual(third_child.required_documents(h, "2024-10-01"),
                         ["health_insurance_proof", "kakuninsho", "ninteiseikyusho"])
        self.assertEqual(third_child.required_documents(h, "2024-09-30"),
                         ["health_insurance_proof", "ninteiseikyusho"])


class KakuninshoLedgerTest(unittest.TestCase):
    def setUp(self):
        # c1 is the 19-year-old 兄姉等 (no supported flag yet: the 確認書 sets it), c2 a 児童 in care.
        self.h = household("L1", "2005-06-10", "2012-05-10")
        self.ledger = third_child.KakuninshoLedger()

    # 機能ID: 0270410
    def test_register_update_inquire_delete(self):
        rec = self.ledger.register(self.h, "c1", "2024-10-01", FIELDS)
        for f in third_child.KAKUNINSHO_FIELDS:
            self.assertEqual(rec[f], FIELDS[f])
        self.assertTrue(rec["supported"])
        self.assertTrue(rec["kakuninsho_required"])
        # 修正: 生計費の負担 stops -> no longer supported, the 確認書 is no longer a required attachment.
        rec = self.ledger.update(self.h, "c1", "2024-11-01", seikeihi_futan=False, occupation="会社員")
        self.assertEqual(rec["occupation"], "会社員")
        self.assertFalse(rec["supported"])
        self.assertFalse(rec["kakuninsho_required"])
        rec = self.ledger.update(self.h, "c1", "2024-12-01", seikeihi_futan=True)
        self.assertTrue(rec["kakuninsho_required"])
        self.assertEqual(self.ledger.inquire(self.h, "c1", "2024-12-01")["school"], "synthetic-university-01")
        self.ledger.delete(self.h, "c1")
        with self.assertRaises(third_child.KakuninshoError):
            self.ledger.inquire(self.h, "c1", "2024-12-01")
        # The record drives the document requirement: without it the sibling is not supported.
        self.assertEqual(third_child.required_documents(third_child.with_kakuninsho(self.h, self.ledger, "2024-12-01"),
                                                        "2024-12-01"), BASE)

    # 機能ID: 0270410
    def test_register_refuses_ineligible_subjects(self):
        bad = [("c1", "2024-09-30"),   # before the reform: the 確認書 did not exist
               ("c2", "2024-10-01"),   # a 児童, not a 兄姉等
               ("c1", "2028-04-01")]   # past the FY end of 22 (2028-03-31)
        for cid, d in bad:
            with self.assertRaises(third_child.KakuninshoError, msg=(cid, d)):
                self.ledger.register(self.h, cid, d, FIELDS)
        with self.assertRaises(third_child.KakuninshoError):
            self.ledger.register(self.h, "c1", "2024-10-01", dict(FIELDS, kango_soto="yes"))
        with self.assertRaises(third_child.KakuninshoError):
            self.ledger.register(self.h, "c1", "2024-10-01", {"occupation": "大学生"})
        self.assertEqual(self.ledger.records, {})
        self.ledger.register(self.h, "c1", "2028-03-31", FIELDS)  # the last counted day is accepted
        self.assertTrue(self.ledger.inquire(self.h, "c1", "2028-03-31")["kakuninsho_required"])
        with self.assertRaises(third_child.KakuninshoError):
            self.ledger.register(self.h, "c1", "2028-03-31", FIELDS)  # no duplicate

    # 機能ID: 0270410
    def test_kango_soto_alone_is_not_support(self):
        self.ledger.register(self.h, "c1", "2024-10-01", dict(FIELDS, kango_soto=False))
        rec = self.ledger.inquire(self.h, "c1", "2024-10-01")
        self.assertFalse(rec["supported"])
        self.assertFalse(rec["kakuninsho_required"])


# 0270412: H22 = A born 2003-04-01 (supported 兄姉等), B 2010-06-15, C 2015-08-20.
#   A reaches 22 on 2025-03-31 (the day before the birthday) -> FY end 22 = 2025-03-31; A is past the FY end of 18.
#   2025-03: A rank 1 (not payable, 0), B rank 2 10,000, C rank 3 30,000 = 40,000.
#   2025-04: A no longer counted: B rank 1 10,000, C rank 2 10,000 = 20,000.  額改定 -20,000.
#   2024-09 (pre-reform): siblings not counted: B 中学生 10,000 + C rank 2 小学生 10,000 = 20,000.
# H21 = D born 2004-06-10 (supported), E 2012-05-10, F 2016-07-20. D: FY end 21 = 2026-03-31, FY end 22 = 2027-03-31.
#   2026-04: D rank 1 (0), E 10,000, F rank 3 30,000 = 40,000; no 額改定 in 2026-04, one in 2027-04 (-20,000).
H22 = household("H22", ("2003-04-01", SUPPORTED), "2010-06-15", "2015-08-20")
H21 = household("H21", ("2004-06-10", SUPPORTED), "2012-05-10", "2016-07-20")


class SiblingCapBatchTest(unittest.TestCase):
    # 機能ID: 0270412
    def test_batch_revision_after_fy_end_of_22(self):
        rows = third_child.batch_revise_at_sibling_cap([H22, H21], "2025-04-01")
        self.assertEqual(rows, [{"household": "H22", "month": "2025-04", "children": ["c1"],
                                 "reason": "第三子加算: 兄姉等が22歳年度末を経過",
                                 "before": 40000, "after": 20000, "delta": -20000}])

    # 機能ID: 0270412
    def test_month_breakdown_on_both_sides_of_the_cap(self):
        self.assertEqual(third_child.breakdown_at_sibling_cap(H22, "2025-03-15")["total"], 40000)
        self.assertEqual(third_child.breakdown_at_sibling_cap(H22, "2025-04-15")["total"], 20000)
        self.assertEqual(third_child.breakdown_at_sibling_cap(H22, "2024-09-15")["total"], 20000)
        self.assertEqual([(r["id"], r["rank"], r["payable"], r["amount"])
                          for r in third_child.breakdown_at_sibling_cap(H21, "2026-04-01")["children"]],
                         [("c1", 1, False, 0), ("c2", 2, True, 10000), ("c3", 3, True, 30000)])

    # 機能ID: 0270412
    def test_no_revision_before_the_cap_or_before_the_reform(self):
        self.assertEqual(third_child.batch_revise_at_sibling_cap([H22, H21], "2025-03-01"), [])
        self.assertEqual(third_child.batch_revise_at_sibling_cap([H22, H21], "2026-04-01"), [])
        # Pre-reform: siblings were never counted, so April 2024 revises nothing for a 2001-04-02 sibling.
        old = household("H23", ("2001-04-02", SUPPORTED), "2010-06-15", "2015-08-20")
        self.assertEqual(third_child.batch_revise_at_sibling_cap([old], "2024-04-01"), [])
        rows = third_child.batch_revise_at_sibling_cap([H21], "2027-04-01")
        self.assertEqual([(r["household"], r["before"], r["after"]) for r in rows], [("H21", 40000, 20000)])


# 0270413: H18 = X born 2007-04-01, Y 2012-05-10, Z 2016-07-20.
#   X reaches 18 on 2025-03-31 -> FY end 18 = 2025-03-31.
#   2025-03: X rank 1 10,000, Y 10,000, Z rank 3 30,000 = 50,000.
#   2025-04, X not supported: X drops out; Y rank 1 10,000, Z rank 2 10,000 = 20,000 (-30,000).
#   2025-04, X supported: X rank 1 counted, not payable (0); Y 10,000, Z rank 3 30,000 = 40,000 (-10,000).
# H18P (pre-reform) = X born 2005-04-01 (FY end 18 = 2023-03-31), Y 2012-05-10, Z 2016-07-20.
#   2023-03: X rank 1 counted, not payable (FY end 15 = 2020-03-31); Y rank 2 小学生 10,000; Z rank 3 15,000 = 25,000.
#   2023-04: Y rank 1 10,000, Z rank 2 10,000 = 20,000 (-5,000).
H18 = household("H18", "2007-04-01", "2012-05-10", "2016-07-20")
H18S = household("H18S", ("2007-04-01", SUPPORTED), "2012-05-10", "2016-07-20")
H18P = household("H18P", "2005-04-01", "2012-05-10", "2016-07-20")


class ChildCapBatchTest(unittest.TestCase):
    # 機能ID: 0270413
    def test_batch_revision_after_fy_end_of_18(self):
        rows = third_child.batch_revise_at_child_cap([H18, H18S], "2025-04-01")
        self.assertEqual([(r["household"], r["month"], r["children"], r["before"], r["after"], r["delta"])
                          for r in rows],
                         [("H18", "2025-04", ["c1"], 50000, 20000, -30000),
                          ("H18S", "2025-04", ["c1"], 50000, 40000, -10000)])

    # 機能ID: 0270413
    def test_month_breakdown_on_both_sides_of_the_cap(self):
        self.assertEqual(third_child.breakdown_at_child_cap(H18, "2025-03-01")["total"], 50000)
        self.assertEqual(third_child.breakdown_at_child_cap(H18, "2025-04-01")["total"], 20000)
        self.assertEqual(third_child.breakdown_at_child_cap(H18S, "2025-04-01")["total"], 40000)

    # 機能ID: 0270413
    def test_pre_reform_batch_keeps_v1_1_behaviour(self):
        self.assertEqual(third_child.breakdown_at_child_cap(H18P, "2023-03-01")["total"], 25000)
        rows = third_child.batch_revise_at_child_cap([H18P, H18], "2023-04-01")
        self.assertEqual([(r["household"], r["before"], r["after"], r["delta"]) for r in rows],
                         [("H18P", 25000, 20000, -5000)])
        # 2024-09 / 2024-10: a 16-year-old (born 2008-06-10, FY end 15 = 2024-03-31) becomes payable at the reform.
        q = household("Q", "2008-06-10", "2014-05-10")
        self.assertEqual(third_child.breakdown_at_child_cap(q, "2024-09-01")["total"], 10000)
        self.assertEqual(third_child.breakdown_at_child_cap(q, "2024-10-01")["total"], 20000)

    # 機能ID: 0270413
    def test_no_revision_outside_april(self):
        self.assertEqual(third_child.batch_revise_at_child_cap([H18, H18S], "2025-03-01"), [])
        self.assertEqual(third_child.batch_revise_at_child_cap([H18, H18S], "2025-05-01"), [])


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
    """Entrypoints vs the reference oracle on generated households, both sides of every effective date (in domain)."""
    DATES = ["2022-10-01", "2023-03-31", "2023-04-01", "2023-12-03", "2023-12-04", "2024-03-31", "2024-04-01",
             "2024-09-30", "2024-10-01", "2025-03-31", "2025-04-01", "2026-03-31", "2026-04-01", "2027-04-01"]

    def setUp(self):
        self.oracle = _oracle()
        if self.oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")
        self.households = self.oracle.generate_households(200, seed=20241001)

    def _agree(self, mine, theirs):
        n = 0
        for h in self.households:
            for d in self.DATES:
                try:
                    expected = theirs(h, d)
                except self.oracle.OutOfDomain:
                    with self.assertRaises(core.OutOfDomain):
                        mine(h, d)
                    continue
                self.assertEqual(mine(h, d), expected, (h["id"], d))
                n += 1
        self.assertGreater(n, 1000)

    def test_required_documents_agree(self):  # 0270410
        self._agree(third_child.required_documents, self.oracle.required_documents)

    def test_sibling_cap_breakdown_agrees(self):  # 0270412
        self._agree(third_child.breakdown_at_sibling_cap, self.oracle.explain)

    def test_child_cap_breakdown_agrees(self):  # 0270413
        self._agree(third_child.breakdown_at_child_cap, self.oracle.explain)

    def test_batches_agree_with_oracle_amounts(self):  # 0270412, 0270413
        for month in ("2023-04-01", "2024-04-01", "2025-04-01", "2026-04-01"):
            for batch in (third_child.batch_revise_at_sibling_cap, third_child.batch_revise_at_child_cap):
                for row in batch(self.households, month):
                    h = next(x for x in self.households if x["id"] == row["household"])
                    self.assertEqual(row["after"], self.oracle.monthly_amount(h, month))
                    self.assertNotEqual(row["children"], [])
