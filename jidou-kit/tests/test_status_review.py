"""Tests for 5.3 現況審査 (jidou_kit.status_review). Offline, stdlib only, synthetic data only.

Expected values are derived by hand from law.json (income_limit 622万 + 38万/扶養 + 44万/老人扶養, income_upper_limit
858万 + 38万/扶養 + 44万/老人扶養, both pre-reform only; 特例給付 5,000/child; rates 15,000 / 10,000 / 30,000).
Cited tests use only data inside this SUT. `OracleAgreementTest` additionally compares the code with the reference
oracle on generated households when the repository's `oracle` package is importable; it is not cited.
"""
import json
import sys
import unittest
from pathlib import Path

from jidou_kit import core, status_review

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "law_cases.json").read_text(encoding="utf-8"))
YEARS = range(2020, 2027)


def household(births, income, dependents=None, elderly=0, employee=True, spouse=None, **by_year):
    """Synthetic household; `income` for every year, overridden per year with y2023=... keywords."""
    incomes = {str(y): income for y in YEARS}
    incomes.update({k[1:]: v for k, v in by_year.items()})
    h = {"id": "S", "children": [{"id": "c%d" % i, "birth_date": b} for i, b in enumerate(births, 1)],
         "income": incomes, "dependents": len(births) if dependents is None else dependents,
         "elderly_dependents": elderly, "claimant": {"employee": employee, "jan1_resident_here": {}}}
    if spouse is not None:
        h["spouse"] = spouse
    return h


def spouse(income, dependents=0, elderly=0, **by_year):
    incomes = {str(y): income for y in YEARS}
    incomes.update({k[1:]: v for k, v in by_year.items()})
    return {"income": incomes, "dependents": dependents, "elderly_dependents": elderly}


def recipient(rid, todoke, h, **kubun):
    return dict({"受給者番号": rid, "現況届": todoke, "household": h}, **kubun)


def child_kubun(n, kubun, hihokensha, amount):
    return {"支給対象児童数": n, "支給区分": kubun, "被用者区分": hihokensha, "月額": amount}


# Pre-reform June 2024 judges 2023 income; two dependents: limit 6,980,000, upper limit 9,340,000.
PRE = "2024-06-15"
TWO = ["2016-07-01", "2018-02-02"]


def ledger_for_auto_review():
    return status_review.StatusReviewLedger([
        recipient("SYN000000000001", "不要", household(["2015-08-20"], 3000000),
                  **child_kubun(1, "児童手当", "被用者", 10000)),
        recipient("SYN000000000002", "不要", household(["2017-05-10"], 3000000),
                  **child_kubun(1, "児童手当", "被用者", 10000)),
        recipient("SYN000000000003", "要", household(TWO, 3000000), **child_kubun(2, "児童手当", "被用者", 20000)),
    ])


class AutoReviewTest(unittest.TestCase):
    # 機能ID: 0270280
    def test_batch_review_updates_and_changes_kubun(self):
        """現況届不要者 only: 税 (8,000,000 with 1 扶養 = 特例給付 band) and 年金 (no longer 被用者) change 区分."""
        ledger = ledger_for_auto_review()
        rows = ledger.auto_review(PRE, tax={"SYN000000000001": {"2023": 8000000}},
                                  pension={"SYN000000000001": {"employee": False}})
        self.assertEqual([r["受給者番号"] for r in rows], ["SYN000000000001", "SYN000000000002"])
        self.assertEqual(rows[0]["変更項目"], ["支給区分", "被用者区分"])
        self.assertEqual(rows[0]["変更後"], child_kubun(1, "特例給付", "非被用者", 5000))
        self.assertEqual(rows[1]["変更項目"], [])
        r1 = ledger.get("SYN000000000001")
        self.assertEqual((r1["支給区分"], r1["月額"], r1["審査日"], r1["審査方法"]), ("特例給付", 5000, PRE, "自動審査"))
        self.assertEqual(r1["household"]["income"]["2023"], 8000000)
        self.assertIsNone(ledger.get("SYN000000000003")["審査日"])  # 現況届提出者 are not auto-reviewed

    # 機能ID: 0270280
    def test_individual_review_from_juki(self):
        """個別: a newborn in 住民記録 raises 支給対象児童数 and the amount (under 3: 15,000)."""
        ledger = ledger_for_auto_review()
        juki = {"SYN000000000002": [{"id": "c1", "birth_date": "2017-05-10"}, {"id": "c2", "birth_date": "2024-03-03"}]}
        rows = ledger.auto_review(PRE, ids=["SYN000000000002"], juki=juki)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["変更項目"], ["支給対象児童数"])
        self.assertEqual(rows[0]["変更後"], child_kubun(2, "児童手当", "被用者", 25000))
        self.assertIsNone(ledger.get("SYN000000000001")["審査日"])
        with self.assertRaises(ValueError):  # a 現況届提出者 cannot be auto-reviewed individually either
            ledger.auto_review(PRE, ids=["SYN000000000003"])
        with self.assertRaises(ValueError):  # source data for someone outside the review is refused
            ledger.auto_review(PRE, ids=["SYN000000000002"], tax={"SYN000000000001": {"2023": 1}})


class SubmittedReviewTest(unittest.TestCase):
    def ledger(self):
        return status_review.StatusReviewLedger([
            recipient("SYN000000000003", "要", household(TWO, 3000000), **child_kubun(2, "児童手当", "被用者", 20000)),
            recipient("SYN000000000004", "要", household(["2019-09-09"], 3000000),
                      **child_kubun(1, "児童手当", "被用者", 10000)),
            recipient("SYN000000000005", "不要", household(["2019-09-09"], 3000000),
                      **child_kubun(1, "児童手当", "被用者", 10000)),
        ])

    # 機能ID: 0270283
    def test_batch_review_of_submitted_todoke(self):
        """現況届 says c1 is no longer 監護; 税 puts 2023 income at 8,000,000 (2 扶養: 特例給付 band)."""
        ledger = self.ledger()
        todoke = {"SYN000000000003": {"提出日": "2024-06-03", "children": [{"id": "c1", "in_care": False}]}}
        out = ledger.review_submitted(PRE, todoke, tax={"SYN000000000003": {"2023": 8000000}})
        self.assertEqual(out["未提出"], ["SYN000000000004"])
        self.assertEqual(len(out["reviewed"]), 1)
        row = out["reviewed"][0]
        self.assertEqual(row["審査方法"], "現況届審査")
        self.assertEqual(row["変更項目"], ["支給対象児童数", "支給区分"])
        self.assertEqual(row["変更後"], child_kubun(1, "特例給付", "被用者", 5000))
        self.assertIsNone(ledger.get("SYN000000000005")["審査日"])

    # 機能ID: 0270283
    def test_rejects_bad_submissions(self):
        ledger = self.ledger()
        with self.assertRaises(ValueError):  # 現況届 from a 提出不要 recipient
            ledger.review_submitted(PRE, {"SYN000000000005": {"提出日": "2024-06-03"}})
        with self.assertRaises(ValueError):  # names a child 住民記録 does not have
            ledger.review_submitted(PRE, {"SYN000000000004": {"提出日": "2024-06-03", "children": [{"id": "c9"}]}})
        with self.assertRaises(ValueError):  # no 提出日
            ledger.review_submitted(PRE, {"SYN000000000004": {}})
        self.assertIsNone(ledger.get("SYN000000000004")["審査日"])
        out = ledger.review_submitted(PRE, {"SYN000000000004": {"提出日": "2024-06-03"}})
        self.assertEqual(out["reviewed"][0]["変更項目"], [])
        self.assertEqual(out["未提出"], ["SYN000000000003"])


class ChangeListTest(unittest.TestCase):
    # 機能ID: 0270281
    def test_change_list_and_report(self):
        ledger = ledger_for_auto_review()
        ledger.auto_review(PRE, tax={"SYN000000000001": {"2023": 8000000}},
                           pension={"SYN000000000001": {"employee": False}})
        rows = ledger.change_list()
        self.assertEqual([(r["受給者番号"], r["変更項目"]) for r in rows],
                         [("SYN000000000001", ["支給区分", "被用者区分"])])
        self.assertEqual(ledger.change_list(since="2024-06-16"), [])
        self.assertEqual(len(ledger.change_list(since=PRE, until=PRE)), 1)
        report = ledger.render_change_list().splitlines()
        self.assertEqual(report[0], "支給要件・支給区分変更対象者一覧")
        self.assertEqual(report[2], "SYN000000000001,2024-06-15,自動審査,支給区分/被用者区分,1,1,児童手当,特例給付,"
                                    "被用者,非被用者,10000,5000")
        self.assertEqual(len(report), 3)


class SpouseIncomeTest(unittest.TestCase):
    # 機能ID: 0270282
    def test_spouse_higher_income_list(self):
        ledger = status_review.StatusReviewLedger([
            recipient("SYN000000000011", "不要", household(["2019-09-09"], 4000000, spouse=spouse(5000000, y2022=3000000))),
            recipient("SYN000000000012", "不要", household(["2019-09-09"], 4000000, spouse=spouse(4000000))),
            recipient("SYN000000000013", "不要", household(["2019-09-09"], 4000000)),
        ])
        self.assertEqual(ledger.spouse_higher_income_list(PRE),  # June 2024 judges 2023 income
                         [{"受給者番号": "SYN000000000011", "所得年": "2023", "受給者所得": 4000000, "配偶者所得": 5000000}])
        self.assertEqual(ledger.spouse_higher_income_list("2024-05-31"), [])  # May judges 2022: spouse lower
        report = ledger.render_spouse_higher_income_list(PRE).splitlines()
        self.assertEqual(report, ["配偶者高所得対象者一覧", "受給者番号,所得年,受給者所得,配偶者所得",
                                  "SYN000000000011,2023,4000000,5000000"])


class ExtinguishTest(unittest.TestCase):
    """受給資格消滅 at or above the 所得上限限度額; tokurei band and post-reform income are not extinguished."""

    # 機能ID: 0270284
    def test_claimant_or_spouse_over_upper_limit_is_extinguished(self):
        ledger = status_review.StatusReviewLedger([
            recipient("SYN000000000021", "不要", household(TWO, 9500000)),             # >= 9,340,000
            recipient("SYN000000000022", "不要", household(TWO, 9340000)),             # equal: 以上 -> over
            recipient("SYN000000000023", "不要", household(TWO, 8000000)),             # 特例給付 band
            recipient("SYN000000000024", "要", household(TWO, 3000000, spouse=spouse(9500000, dependents=2))),
        ])
        rows = ledger.extinguish_over_limit(PRE)
        self.assertEqual([(r["受給者番号"], r["対象者"]) for r in rows],
                         [("SYN000000000021", ["受給者"]), ("SYN000000000022", ["受給者"]),
                          ("SYN000000000024", ["配偶者"])])
        self.assertEqual(ledger.get("SYN000000000021")["status"], status_review.STATUS_EXTINGUISHED)
        self.assertEqual(ledger.get("SYN000000000021")["消滅日"], PRE)
        self.assertEqual(ledger.get("SYN000000000023")["status"], status_review.STATUS_ACTIVE)
        self.assertEqual([c["変更項目"][0] for c in ledger.change_list()], ["受給資格"] * 3)
        self.assertEqual(ledger.extinguish_over_limit(PRE), [])  # already extinguished; nothing left over

    # 機能ID: 0270284
    def test_elderly_dependent_raises_upper_limit_by_44(self):
        """2 扶養 of which 1 老人: upper limit 8,580,000 + 380,000 + 440,000 = 9,400,000."""
        ledger = status_review.StatusReviewLedger([
            recipient("SYN000000000031", "不要", household(TWO, 9370000, dependents=2, elderly=1)),
            recipient("SYN000000000032", "不要", household(TWO, 9400000, dependents=2, elderly=1)),
        ])
        rows = ledger.extinguish_over_limit(PRE, ids=["SYN000000000031", "SYN000000000032"])
        self.assertEqual([r["受給者番号"] for r in rows], ["SYN000000000032"])
        self.assertEqual(status_review.review_month(ledger.get("SYN000000000031")["household"], PRE)["total"],
                         5000 + 5000)

    # 機能ID: 0270284
    def test_no_income_limit_after_reform(self):
        """From 2024-10-01 law.json has no income limit: 11,000,000 is paid in full and never extinguished."""
        ledger = status_review.StatusReviewLedger([
            recipient("SYN000000000041", "不要", household(TWO, 11000000)),
        ])
        for as_of in ("2024-10-15", "2025-06-15"):
            self.assertEqual(ledger.extinguish_over_limit(as_of), [])
            self.assertEqual(status_review.over_limit_persons(ledger.get("SYN000000000041")["household"], as_of), [])
        self.assertEqual(ledger.get("SYN000000000041")["status"], status_review.STATUS_ACTIVE)
        rows = ledger.auto_review("2024-10-15")
        self.assertEqual(rows[0]["変更後"], child_kubun(2, "児童手当", "被用者", 20000))

    # 機能ID: 0270284
    def test_hand_derived_months(self):
        """The 62 hand-derived months (law_cases.json): the review judges each month's amount like the table."""
        wrong = [(c["id"], c["expected"]) for c in CASES["amount_cases"]
                 if status_review.review_month(c["household"], c["as_of"])["total"] != c["expected"]]
        self.assertEqual(wrong, [])

    # 機能ID: 0270284
    def test_out_of_domain_and_bad_ids(self):
        with self.assertRaises(core.OutOfDomain):
            status_review.over_limit_persons(household(TWO, 9500000), "2022-09-30")
        ledger = status_review.StatusReviewLedger([recipient("SYN000000000051", "不要", household(TWO, 3000000))])
        with self.assertRaises(ValueError):
            ledger.extinguish_over_limit(PRE, ids=["SYN000000000099"])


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
    """review_month vs oracle.explain on generated households, both sides of 2022-10-01 and 2024-10-01 (uncited)."""
    DATES = ["2022-10-01", "2023-05-31", "2023-06-01", "2024-05-31", "2024-06-01", "2024-09-30", "2024-10-01",
             "2025-06-01", "2026-06-01"]

    def setUp(self):
        self.oracle = _oracle()
        if self.oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")

    def test_review_agrees_with_oracle(self):
        n = 0
        for h in self.oracle.generate_households(80, seed=20241001):
            for d in self.DATES:
                expected = self.oracle.explain(h, d)
                n += 1
                self.assertEqual(status_review.review_month(h, d), expected, (h["id"], d))
                self.assertEqual(status_review.over_limit_persons(h, d),
                                 ["受給者"] if expected["income_status"] == "over" else [], (h["id"], d))
        with self.assertRaises(self.oracle.OutOfDomain):
            self.oracle.explain(h, "2022-09-30")
        with self.assertRaises(core.OutOfDomain):
            status_review.review_month(h, "2022-09-30")
        self.assertGreater(n, 500)


if __name__ == "__main__":
    unittest.main()
