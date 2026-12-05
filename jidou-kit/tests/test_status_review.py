"""Tests for 5.3 現況審査 (jidou_kit.status_review). Offline, stdlib only, synthetic data only.

Expected values (v2.0) are derived by hand from law.json (income_limit 622万 + 38万/扶養 + 44万/老人扶養, income_upper_limit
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


def reqs(n, amount, shotoku="適合"):
    """The 支給要件 + 月額 a review stores (v2.0: no 支給区分 / 被用者区分)."""
    return {"支給対象児童数": n, "所得要件": shotoku, "月額": amount}


# Pre-reform June 2024 judges 2023 income; two dependents: limit 6,980,000, upper limit 9,340,000.
PRE = "2024-06-15"
# Post-reform, after the v2.0 適合基準日 2026-04-01: June 2026 judges 2025 income; law.json has no income limit.
POST = "2026-06-15"
TWO = ["2016-07-01", "2018-02-02"]


def ledger_for_auto_review():
    return status_review.StatusReviewLedger([
        recipient("SYN000000000001", "不要", household(["2015-08-20"], 3000000), **reqs(1, 10000)),
        recipient("SYN000000000002", "不要", household(["2017-05-10"], 3000000), **reqs(1, 10000)),
        recipient("SYN000000000003", "要", household(TWO, 3000000), **reqs(2, 20000)),
    ])


class AutoReviewTest(unittest.TestCase):
    # 機能ID: 0270432
    def test_batch_review_updates(self):
        """現況届不要者 only, 一括: 税 12,000,000 and 年金 (no longer 被用者) update the record; no limit, no 区分変更."""
        ledger = ledger_for_auto_review()
        rows = ledger.auto_review(POST, tax={"SYN000000000001": {"2025": 12000000}},
                                  pension={"SYN000000000001": {"employee": False}})
        self.assertEqual([r["受給者番号"] for r in rows], ["SYN000000000001", "SYN000000000002"])
        self.assertEqual([r["変更項目"] for r in rows], [[], []])
        self.assertEqual(rows[0]["変更後"], reqs(1, 10000))
        r1 = ledger.get("SYN000000000001")
        self.assertEqual((r1["月額"], r1["審査日"], r1["審査方法"]), (10000, POST, "自動審査"))
        self.assertEqual(r1["household"]["income"]["2025"], 12000000)
        self.assertIs(r1["household"]["claimant"]["employee"], False)
        self.assertNotIn("支給区分", r1)
        self.assertNotIn("被用者区分", r1)
        self.assertIsNone(ledger.get("SYN000000000003")["審査日"])  # 現況届提出者 are not auto-reviewed

    # 機能ID: 0270432
    def test_individual_review_from_juki(self):
        """個別: a newborn in 住民基本台帳 raises 支給対象児童数 and the amount (under 3: 15,000)."""
        ledger = ledger_for_auto_review()
        juki = {"SYN000000000002": [{"id": "c1", "birth_date": "2017-05-10"}, {"id": "c2", "birth_date": "2026-03-03"}]}
        rows = ledger.auto_review(POST, ids=["SYN000000000002"], juki=juki)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["変更項目"], ["支給対象児童数"])
        self.assertEqual(rows[0]["変更後"], reqs(2, 25000))
        self.assertIsNone(ledger.get("SYN000000000001")["審査日"])
        with self.assertRaises(ValueError):  # a 現況届提出者 cannot be auto-reviewed individually either
            ledger.auto_review(POST, ids=["SYN000000000003"])
        with self.assertRaises(ValueError):  # source data for someone outside the review is refused
            ledger.auto_review(POST, ids=["SYN000000000002"], tax={"SYN000000000001": {"2025": 1}})
        with self.assertRaises(ValueError):  # unknown 受給者番号
            ledger.auto_review(POST, ids=["SYN000000000099"])

    # 機能ID: 0270432
    def test_pre_reform_months_judge_the_income_requirement(self):
        """June 2024 (1 扶養): 9,500,000 >= 8,960,000 is a 所得要件 change; 8,000,000 (特例給付) only moves the 月額."""
        ledger = ledger_for_auto_review()
        rows = ledger.auto_review(PRE, tax={"SYN000000000001": {"2023": 9500000},
                                            "SYN000000000002": {"2023": 8000000}})
        self.assertEqual([r["変更項目"] for r in rows], [["所得要件"], []])
        self.assertEqual(rows[0]["変更後"], reqs(1, 0, "所得上限超過"))
        self.assertEqual(rows[1]["変更後"], reqs(1, 5000))
        self.assertNotIn("支給区分", ledger.get("SYN000000000002"))


class SubmittedReviewTest(unittest.TestCase):
    def ledger(self):
        return status_review.StatusReviewLedger([
            recipient("SYN000000000003", "要", household(TWO, 3000000), **reqs(2, 20000)),
            recipient("SYN000000000004", "要", household(["2019-09-09"], 3000000), **reqs(1, 10000)),
            recipient("SYN000000000005", "不要", household(["2019-09-09"], 3000000), **reqs(1, 10000)),
        ])

    # 機能ID: 0270434
    def test_batch_review_of_submitted_todoke(self):
        """現況届 says c1 is no longer 監護; 税 puts 2025 income at 12,000,000 (no limit from 2024-10-01)."""
        ledger = self.ledger()
        todoke = {"SYN000000000003": {"提出日": "2026-06-03", "children": [{"id": "c1", "in_care": False}]}}
        out = ledger.review_submitted(POST, todoke, tax={"SYN000000000003": {"2025": 12000000}})
        self.assertEqual(out["未提出"], ["SYN000000000004"])
        self.assertEqual(len(out["reviewed"]), 1)
        row = out["reviewed"][0]
        self.assertEqual(row["審査方法"], "現況届審査")
        self.assertEqual(row["変更項目"], ["支給対象児童数"])
        self.assertEqual(row["変更後"], reqs(1, 10000))
        r3 = ledger.get("SYN000000000003")
        self.assertEqual((r3["月額"], r3["審査日"], r3["household"]["income"]["2025"]), (10000, POST, 12000000))
        self.assertIsNone(ledger.get("SYN000000000005")["審査日"])

    # 機能ID: 0270434
    def test_rejects_bad_submissions(self):
        ledger = self.ledger()
        with self.assertRaises(ValueError):  # 現況届 from a 提出不要 recipient
            ledger.review_submitted(POST, {"SYN000000000005": {"提出日": "2026-06-03"}})
        with self.assertRaises(ValueError):  # names a child 住民基本台帳 does not have
            ledger.review_submitted(POST, {"SYN000000000004": {"提出日": "2026-06-03", "children": [{"id": "c9"}]}})
        with self.assertRaises(ValueError):  # no 提出日
            ledger.review_submitted(POST, {"SYN000000000004": {}})
        self.assertIsNone(ledger.get("SYN000000000004")["審査日"])
        out = ledger.review_submitted(POST, {"SYN000000000004": {"提出日": "2026-06-03"}})
        self.assertEqual(out["reviewed"][0]["変更項目"], [])
        self.assertEqual(out["未提出"], ["SYN000000000003"])


class ChangeListTest(unittest.TestCase):
    # 機能ID: 0270433
    def test_change_list_and_report(self):
        """Only 支給要件 changes are listed: the newborn is; 税 12,000,000 and the 年金 change are not."""
        ledger = ledger_for_auto_review()
        juki = {"SYN000000000002": [{"id": "c1", "birth_date": "2017-05-10"}, {"id": "c2", "birth_date": "2026-03-03"}]}
        ledger.auto_review(POST, juki=juki, tax={"SYN000000000001": {"2025": 12000000}},
                           pension={"SYN000000000001": {"employee": False}})
        rows = ledger.change_list()
        self.assertEqual([(r["受給者番号"], r["変更項目"]) for r in rows], [("SYN000000000002", ["支給対象児童数"])])
        self.assertEqual(ledger.change_list(since="2026-06-16"), [])
        self.assertEqual(len(ledger.change_list(since=POST, until=POST)), 1)
        report = ledger.render_change_list().splitlines()
        self.assertEqual(report[0], "支給要件変更対象者一覧")
        self.assertEqual(report[1], "受給者番号,審査日,審査方法,変更項目,変更前支給対象児童数,変更後支給対象児童数,"
                                    "変更前所得要件,変更後所得要件,変更前月額,変更後月額")
        self.assertEqual(report[2], "SYN000000000002,2026-06-15,自動審査,支給対象児童数,1,2,適合,適合,10000,25000")
        self.assertEqual(len(report), 3)

    # 機能ID: 0270433
    def test_change_list_includes_submitted_and_extinguished(self):
        ledger = status_review.StatusReviewLedger([
            recipient("SYN000000000006", "要", household(TWO, 3000000), **reqs(2, 20000)),
            recipient("SYN000000000007", "不要", household(TWO, 9500000), **reqs(2, 0, "所得上限超過")),
        ])
        ledger.review_submitted("2024-06-15", {"SYN000000000006": {
            "提出日": "2024-06-03", "children": [{"id": "c2", "in_care": False}]}})
        ledger.extinguish_over_limit("2024-06-15", ids=["SYN000000000007"])
        self.assertEqual([(r["受給者番号"], r["審査方法"], r["変更項目"]) for r in ledger.change_list()],
                         [("SYN000000000006", "現況届審査", ["支給対象児童数"]),
                          ("SYN000000000007", "受給資格消滅", ["受給資格"])])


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
        self.assertEqual(rows[0]["変更後"], reqs(2, 20000))

    # 機能ID: 0270284
    def test_boundaries_of_each_effective_date(self):
        """9,500,000 with 2 扶養: over the 9,340,000 upper limit on 2022-10-01 and 2024-09-30, not from 2024-10-01."""
        h = household(TWO, 9500000)
        for as_of, persons in (("2022-10-01", ["受給者"]), ("2024-09-30", ["受給者"]),
                               ("2024-10-01", []), ("2026-04-01", [])):
            self.assertEqual(status_review.over_limit_persons(h, as_of), persons, as_of)
            ledger = status_review.StatusReviewLedger([recipient("SYN000000000061", "不要", h)])
            self.assertEqual([r["対象者"] for r in ledger.extinguish_over_limit(as_of)], [persons] if persons else [],
                             as_of)
        self.assertEqual(status_review.review_month(h, "2024-09-30")["total"], 0)
        self.assertEqual(status_review.review_month(h, "2024-10-01")["total"], 20000)
        # 6,980,000 limit, 2 扶養 (1 老人 -> +440,000 not 380,000): 7,000,000 is 特例給付 at 2 扶養, 児童手当 at 1 老人.
        self.assertEqual(status_review.review_month(household(TWO, 7000000), "2024-09-30")["total"], 10000)
        self.assertEqual(status_review.review_month(household(TWO, 7000000, elderly=1), "2024-09-30")["total"], 20000)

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
