"""Tests for 1.2 認定審査 (jidou_kit.review). Offline, stdlib only, synthetic data only.

Cited tests for the law-linked 0270217 use hand-derived households (expectations worked out from law.json by hand,
each with its reason) and `law_cases.json`. `OracleAgreementTest` additionally compares `review_documents` with the
reference oracle on generated households when the repository's `oracle` package is importable; it is not cited.

Every cited 0270217 test asserts the review findings before it registers a 審査結果, so a broken document rule shows
up as an assertion failure rather than as an error further on.
"""
import copy
import json
import unittest
from pathlib import Path

from jidou_kit import core, review

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "law_cases.json").read_text(encoding="utf-8"))


def child(cid, birth, **flags):
    return dict({"id": cid, "birth_date": birth}, **flags)


def make_case(children, submitted, employee=False, claimed="2024-10-15", start="2024-11", income=None,
              account=True, claimant="SYN000000000001", jan1=None):
    household = {"id": "R01", "children": children,
                 "income": income if income is not None else {str(y): 3000000 for y in range(2020, 2027)},
                 "dependents": len(children), "elderly_dependents": 0,
                 "claimant": {"employee": employee, "jan1_resident_here": jan1 or {}}}
    return {"請求者番号": claimant, "請求年月日": claimed, "請求事由": "出生", "認定開始月": start,
            "application": {"household": household, "submitted": list(submitted)},
            "口座": {"登録": True, "名義一致": True} if account else None}


def codes(findings, kind):
    return [f["code"] for f in findings[kind]]


# Hand-derived post-reform households (認定請求 2024-10-15, 認定開始月 2024-11; law.json from 2024-10-01: 児童 and
# 支給対象 through the FY end of age 18; supported 兄姉等 counted through the FY end of age 22; the 確認書 is required
# when a counted 兄姉等 is declared with a 児童).
# 19-year-old born 2005-06-01: reached 18 on 2023-05-31, FY end of 18 = 2024-03-31 -> not a 児童 in 2024-11;
# supported, FY end of 22 = 2028-03-31 -> a counted 兄姉等, even though not in the claimant's care.
SIBLING_19_NOT_IN_CARE = [child("a1", "2015-08-20"), child("a2", "2005-06-01", supported=True, in_care=False)]
# 18-year-old born 2006-08-01: reached 18 on 2024-07-31, FY end of 18 = 2025-03-31 -> still a 児童 (in care);
# 21-year-old born 2003-05-01, supported: a counted 兄姉等. So the 確認書 is required.
CHILD_18_WITH_SIBLING_21 = [child("b1", "2006-08-01"), child("b2", "2003-05-01", supported=True, in_care=False)]


class ReviewErrorTest(unittest.TestCase):
    """0270217: errors stop 認定; documents and age caps come from law.json."""

    # 機能ID: 0270217
    def test_missing_document_is_an_error_and_blocks_approval(self):
        """被用者 with only the 認定請求書: the health-insurance document is missing -> 書類不備エラー, no 認定."""
        case = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"], employee=True)
        findings = review.examine(case)
        self.assertEqual(codes(findings, "errors"), [review.E_DOCUMENT])
        self.assertIn("health_insurance_proof", findings["errors"][0]["message"])
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202410150001", case, "2024-10-20")
        with self.assertRaises(review.ReviewError) as raised:
            ledger.decide("SYN202410150001", review.RESULT_APPROVED, "2024-10-20")
        self.assertEqual(codes(raised.exception.findings, "errors"), [review.E_DOCUMENT])
        self.assertEqual(ledger.inquire("SYN202410150001")["審査状況"], review.STATUS_REVIEW)
        self.assertIsNone(ledger.inquire("SYN202410150001")["認定番号"])

    # 機能ID: 0270217
    def test_complete_documents_allow_approval(self):
        case = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho", "health_insurance_proof"], employee=True)
        findings = review.examine(case)
        self.assertEqual(findings, {"errors": [], "warnings": []})
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202410150002", case, "2024-10-20")
        record = ledger.decide("SYN202410150002", review.RESULT_APPROVED, "2024-10-20")
        self.assertEqual((record["審査結果"], record["審査状況"], record["支給開始年月"]),
                         (review.RESULT_APPROVED, review.STATUS_APPROVED, "2024-11"))

    # 機能ID: 0270217
    def test_sibling_past_age_18_needs_kakuninsho(self):
        """A supported 19-year-old is a counted 兄姉等 (not a 児童, care not required): 確認書 missing -> error."""
        case = make_case(SIBLING_19_NOT_IN_CARE, ["ninteiseikyusho"])
        findings = review.examine(case)
        self.assertEqual(codes(findings, "errors"), [review.E_DOCUMENT])
        self.assertIn("kakuninsho", findings["errors"][0]["message"])
        complete = make_case(SIBLING_19_NOT_IN_CARE, ["ninteiseikyusho", "kakuninsho"])
        self.assertEqual(review.examine(complete), {"errors": [], "warnings": []})

    # 機能ID: 0270217
    def test_child_of_18_is_still_a_child_with_a_counted_sibling(self):
        """An 18-year-old before the FY end of 18 is a 児童, so the supported 21-year-old needs the 確認書."""
        case = make_case(CHILD_18_WITH_SIBLING_21, ["ninteiseikyusho"])
        findings = review.examine(case)
        self.assertEqual(codes(findings, "errors"), [review.E_DOCUMENT])
        self.assertIn("kakuninsho", findings["errors"][0]["message"])
        complete = make_case(CHILD_18_WITH_SIBLING_21, ["ninteiseikyusho", "kakuninsho"])
        self.assertEqual(review.examine(complete), {"errors": [], "warnings": []})

    # 機能ID: 0270217
    def test_hand_derived_intake_cases_as_review_findings(self):
        """The 20 hand-derived applications: a hold is a 書類不備エラー naming each missing type; accept is none."""
        wrong = []
        for c in CASES["intake_cases"]:
            documents = review.review_documents(c["application"], c["as_of"])
            if documents != c["expected"]:
                wrong.append((c["id"], documents, c["expected"]))
        self.assertEqual(wrong, [])

    # 機能ID: 0270217
    def test_age_error(self):
        """Pre-reform (2024-06): cap 18 for a 児童, siblings not counted. A 19-year-old is 年齢上支給対象外."""
        kids = [child("d1", "2017-05-10"), child("d2", "2004-06-01", supported=True)]
        case = make_case(kids, ["ninteiseikyusho"], claimed="2024-06-15", start="2024-07")
        findings = review.examine(case)
        self.assertEqual(codes(findings, "errors"), [review.E_CHILD_AGE])
        self.assertIn("d2", findings["errors"][0]["message"])
        # Post-reform the same supported 20-year-old is a counted 兄姉等, not an error (確認書 attached).
        later = make_case(kids, ["ninteiseikyusho", "kakuninsho"])
        self.assertEqual(review.examine(later)["errors"], [])
        # A 23-year-old (past FY end of 22) is outside every cap.
        old = make_case([child("e1", "2017-05-10"), child("e2", "2001-04-10", supported=True)], ["ninteiseikyusho"])
        self.assertEqual(codes(review.examine(old), "errors"), [review.E_CHILD_AGE])

    # 機能ID: 0270217
    def test_input_error(self):
        case = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"])
        del case["請求事由"]
        case["認定開始月"] = "2024-13"
        findings = review.examine(case)
        self.assertEqual(codes(findings, "errors"), [review.E_INPUT, review.E_INPUT])
        empty = make_case([], ["ninteiseikyusho"])
        self.assertEqual(codes(review.examine(empty), "errors"), [review.E_INPUT])
        # With every required item entered, the same case reaches the document and age checks and passes.
        self.assertEqual(review.examine(make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"])),
                         {"errors": [], "warnings": []})

    # 機能ID: 0270217
    def test_duplicate_child_error(self):
        """A child already 対象児童 of another approved claimant cannot be approved again."""
        ledger = review.ReviewLedger()
        first = make_case([child("SYNC01", "2017-05-10")], ["ninteiseikyusho"])
        second = make_case([child("SYNC01", "2017-05-10")], ["ninteiseikyusho"], claimant="SYN000000000002")
        self.assertEqual(review.examine(first)["errors"], [])
        ledger.open_review("SYN202410150010", first, "2024-10-20")
        ledger.open_review("SYN202410150011", second, "2024-10-20")
        ledger.decide("SYN202410150010", review.RESULT_APPROVED, "2024-10-20")
        self.assertEqual(codes(ledger.examine("SYN202410150011"), "errors"), [review.E_CHILD_DUPLICATE])
        with self.assertRaises(review.ReviewError):
            ledger.decide("SYN202410150011", review.RESULT_APPROVED, "2024-10-21")
        # Once the first 認定 is deleted, the child is no longer registered elsewhere.
        ledger.delete_result("SYN202410150010", "2024-10-22", "誤認定")
        self.assertEqual(ledger.examine("SYN202410150011")["errors"], [])

    # 機能ID: 0270217
    def test_warnings_need_confirmation(self):
        """口座 / 市民税データ / 認定開始月 warnings: 認定 proceeds only once each one is confirmed."""
        income = {"2022": 3000000}  # 2024-07 judges 2023 income (pre-reform, limit in force): missing
        case = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"], claimed="2024-06-15", start="2024-08",
                         income=income, account=False)
        findings = review.examine(case)
        self.assertEqual(findings["errors"], [])
        self.assertEqual(codes(findings, "warnings"), [review.W_ACCOUNT, review.W_TAX, review.W_START_MONTH])
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202406150001", case, "2024-06-20")
        with self.assertRaises(review.ReviewError) as raised:
            ledger.decide("SYN202406150001", review.RESULT_APPROVED, "2024-06-20",
                          proceed=[review.W_ACCOUNT, review.W_TAX])
        self.assertEqual(codes(raised.exception.findings, "warnings"), [review.W_START_MONTH])
        record = ledger.decide("SYN202406150001", review.RESULT_APPROVED, "2024-06-20",
                               proceed=[review.W_ACCOUNT, review.W_TAX, review.W_START_MONTH])
        self.assertEqual(record["審査状況"], review.STATUS_APPROVED)

    # 機能ID: 0270217
    def test_account_name_mismatch_and_no_tax_warning_after_reform(self):
        """Post-reform there is no income limit (law.json null), so no 市民税データ索引ワーニング."""
        case = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"], income={})
        case["口座"] = {"登録": True, "名義一致": False}
        findings = review.examine(case)
        self.assertEqual(codes(findings, "warnings"), [review.W_ACCOUNT])
        self.assertIn("口座名義", findings["warnings"][0]["message"])


class ResultTest(unittest.TestCase):
    """0270398: 審査結果 registration, correction, deletion and inquiry."""

    def setUp(self):
        self.ledger = review.ReviewLedger()
        self.ok = make_case([child("c1", "2017-05-10")], ["ninteiseikyusho"])
        self.ledger.open_review("SYN202410150020", self.ok, "2024-10-16")

    # 機能ID: 0270400
    def test_approval_notice(self):
        receipt = "SYN202410150020"
        with self.assertRaises(ValueError):
            self.ledger.decision_notice(receipt, "2024-10-20")
        self.ledger.decide(receipt, review.RESULT_APPROVED, "2024-10-20")
        with self.assertRaises(ValueError):
            self.ledger.decision_notice(receipt, "2024-10-19")
        notice = self.ledger.decision_notice(receipt, "2024-10-21")
        self.assertEqual(notice["本文"].splitlines(), [
            "児童手当　認定・認定請求却下 通知書", "受付番号: " + receipt, "発行年月日: 2024-10-21",
            "決定年月日: 2024-10-20", "審査結果: 認定", "認定番号: 0000001", "支給区分: 児童手当",
            "支給開始年月: 2024-11"])
        self.assertEqual((notice["審査結果"], notice["発行年月日"]), ("認定", "2024-10-21"))

    # 機能ID: 0270400
    def test_rejection_notice(self):
        receipt = "SYN202410150020"
        self.ledger.decide(receipt, review.RESULT_REJECTED, "2024-10-20", reason="受給資格なし")
        notice = self.ledger.decision_notice(receipt, "2024-10-22", form="facility")
        self.assertEqual(notice["本文"].splitlines(), [
            "児童手当　認定・認定請求却下 通知書（施設等受給者用）", "受付番号: " + receipt,
            "発行年月日: 2024-10-22", "決定年月日: 2024-10-20", "審査結果: 却下", "認定却下事由: 受給資格なし"])
        self.assertEqual(notice["審査結果"], "却下")
        self.ledger.delete_result(receipt, "2024-10-23", "入力誤り")
        with self.assertRaises(ValueError):
            self.ledger.decision_notice(receipt, "2024-10-24")

    # 機能ID: 0270398
    def test_register_correct_delete_inquire(self):
        self.assertEqual(self.ledger.inquire("SYN202410150020")["審査状況"], review.STATUS_REVIEW)
        record = self.ledger.decide("SYN202410150020", review.RESULT_APPROVED, "2024-10-20", category="児童手当")
        self.assertEqual(self.ledger.inquire("SYN202410150020"),
                         {"受付番号": "SYN202410150020", "審査結果": "認定", "認定却下事由": None, "支給区分": "児童手当",
                          "認定年月日": "2024-10-20", "支給開始年月": "2024-11", "認定番号": record["認定番号"],
                          "審査状況": "認定済"})
        self.ledger.correct("SYN202410150020", {"支給開始年月": "2024-12"}, "2024-10-21", "開始月訂正")
        self.assertEqual(self.ledger.inquire("SYN202410150020")["支給開始年月"], "2024-12")
        with self.assertRaises(ValueError):
            self.ledger.correct("SYN202410150020", {"審査結果": "却下"}, "2024-10-21", "x")
        with self.assertRaises(ValueError):
            self.ledger.correct("SYN202410150020", {"支給区分": "その他"}, "2024-10-21", "x")
        with self.assertRaises(ValueError):  # already decided
            self.ledger.decide("SYN202410150020", review.RESULT_REJECTED, "2024-10-21", reason="x")
        deleted = self.ledger.delete_result("SYN202410150020", "2024-10-22", "入力誤り")
        self.assertEqual((deleted["審査結果"], deleted["認定番号"], deleted["審査状況"]),
                         (None, None, review.STATUS_REVIEW))

    # 機能ID: 0270398
    def test_rejection_needs_a_reason(self):
        with self.assertRaises(ValueError):
            self.ledger.decide("SYN202410150020", review.RESULT_REJECTED, "2024-10-20")
        record = self.ledger.decide("SYN202410150020", review.RESULT_REJECTED, "2024-10-20", reason="受給資格なし")
        self.assertEqual((record["審査結果"], record["認定却下事由"], record["認定番号"], record["審査状況"]),
                         ("却下", "受給資格なし", None, review.STATUS_REJECTED))
        with self.assertRaises(ValueError):
            self.ledger.decide("SYN202410150020", "保留", "2024-10-20")


class NumberTest(unittest.TestCase):
    # 機能ID: 0270214
    def test_automatic_numbers(self):
        ledger = review.ReviewLedger()
        numbers = []
        for i in range(3):
            no = "SYN20241015003%d" % i
            ledger.open_review(no, make_case([child("n%d" % i, "2017-05-10")], ["ninteiseikyusho"]), "2024-10-16")
            numbers.append(ledger.decide(no, review.RESULT_APPROVED, "2024-10-20")["認定番号"])
        self.assertEqual(numbers, ["0000001", "0000002", "0000003"])
        self.assertEqual(ledger.assign_number(), "0000004")

    # 機能ID: 0270214
    # 機能ID: 0270215
    def test_automatic_numbering_skips_manual_numbers(self):
        ledger = review.ReviewLedger()
        self.assertEqual(ledger.assign_manual_number("0000002"), "0000002")
        self.assertEqual([ledger.assign_number(), ledger.assign_number()], ["0000001", "0000003"])

    # 機能ID: 0270215
    def test_manual_number_is_checked_for_duplicates(self):
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202410150040", make_case([child("m1", "2017-05-10")], ["ninteiseikyusho"]),
                           "2024-10-16")
        ledger.open_review("SYN202410150041", make_case([child("m2", "2017-05-10")], ["ninteiseikyusho"]),
                           "2024-10-16")
        record = ledger.decide("SYN202410150040", review.RESULT_APPROVED, "2024-10-20", nintei_no="1234567")
        self.assertEqual(record["認定番号"], "1234567")
        with self.assertRaises(ValueError):
            ledger.decide("SYN202410150041", review.RESULT_APPROVED, "2024-10-20", nintei_no="1234567")
        with self.assertRaises(ValueError):
            ledger.assign_manual_number("12345")
        self.assertIsNone(ledger.inquire("SYN202410150041")["認定番号"])
        # A deleted 認定's number is not reissued either.
        ledger.delete_result("SYN202410150040", "2024-10-21", "誤り")
        with self.assertRaises(ValueError):
            ledger.assign_manual_number("1234567")


class TaxTest(unittest.TestCase):
    # 機能ID: 0270213
    def test_extract_and_register_missing_tax_information(self):
        """認定開始月 2024-07 judges 2023 income; 2025-03 judges 2023 (January-May: two years back)."""
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202406150050", make_case([child("t1", "2017-05-10")], ["ninteiseikyusho"],
                           claimed="2024-06-15", start="2024-07", income={"2022": 1}), "2024-06-16")
        ledger.open_review("SYN202502100051", make_case([child("t2", "2017-05-10")], ["ninteiseikyusho"],
                           claimed="2025-02-10", start="2025-03", income={"2023": 2000000},
                           claimant="SYN000000000002"), "2025-02-11")
        self.assertEqual(ledger.tax_missing(),
                         [{"受付番号": "SYN202406150050", "請求者番号": "SYN000000000001", "対象年": 2023}])
        self.assertEqual(ledger.register_tax("SYN202406150050", 2023, 2500000, "2024-06-20"),
                         {"2022": 1, "2023": 2500000})
        self.assertEqual(ledger.tax_missing(), [])
        self.assertEqual(review.examine(ledger.records["SYN202406150050"]["case"])["warnings"], [])
        with self.assertRaises(ValueError):
            ledger.register_tax("SYN202406150050", 2023, -1, "2024-06-20")


class HistoryTest(unittest.TestCase):
    # 機能ID: 0270216
    def test_history_is_kept_and_queryable(self):
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202410150060", make_case([child("h1", "2017-05-10")], ["ninteiseikyusho"]),
                           "2024-10-16")
        ledger.decide("SYN202410150060", review.RESULT_APPROVED, "2024-10-20")
        ledger.correct("SYN202410150060", {"支給区分": "特例給付"}, "2024-10-25", "区分訂正")
        ledger.delete_result("SYN202410150060", "2024-11-01", "誤認定")
        history = ledger.review_history("SYN202410150060")
        self.assertEqual([h["操作"] for h in history], ["審査登録", "審査結果登録", "審査結果修正", "審査結果削除"])
        self.assertEqual(history[2]["事由"], "区分訂正")
        self.assertEqual((history[2]["before"]["支給区分"], history[2]["after"]["支給区分"]), ("児童手当", "特例給付"))
        self.assertIsNone(ledger.state_on("SYN202410150060", "2024-10-15"))
        self.assertEqual(ledger.state_on("SYN202410150060", "2024-10-16")["審査状況"], review.STATUS_REVIEW)
        self.assertEqual(ledger.state_on("SYN202410150060", "2024-10-22")["支給区分"], "児童手当")
        self.assertEqual(ledger.state_on("SYN202410150060", "2024-10-31")["支給区分"], "特例給付")
        self.assertIsNone(ledger.state_on("SYN202410150060", "2024-11-01")["審査結果"])
        # History entries are copies: editing them does not change the ledger.
        history[0]["操作"] = "x"
        self.assertEqual(ledger.review_history("SYN202410150060")[0]["操作"], "審査登録")


class IncomeWarningTest(unittest.TestCase):
    # 機能ID: 0270218
    def test_spouse_with_higher_income_warns(self):
        case = make_case([child("w1", "2017-05-10")], ["ninteiseikyusho"], income={"2023": 3000000})
        case["配偶者所得"] = {"2023": 4000000}
        self.assertEqual(codes({"w": review.income_status_warning(case)}, "w"), [review.W_INCOME])
        findings = review.examine(case)
        self.assertEqual(codes(findings, "warnings"), [review.W_INCOME])
        ledger = review.ReviewLedger()
        ledger.open_review("SYN202410150070", case, "2024-10-16")
        with self.assertRaises(review.ReviewError):
            ledger.decide("SYN202410150070", review.RESULT_APPROVED, "2024-10-20")
        record = ledger.decide("SYN202410150070", review.RESULT_APPROVED, "2024-10-20", proceed=[review.W_INCOME])
        self.assertEqual(record["審査状況"], review.STATUS_APPROVED)

    # 機能ID: 0270218
    def test_no_warning_when_claimant_earns_more_or_data_missing(self):
        case = make_case([child("w2", "2017-05-10")], ["ninteiseikyusho"], income={"2023": 3000000})
        self.assertEqual(review.income_status_warning(case), [])
        case["配偶者所得"] = {"2023": 3000000}
        self.assertEqual(review.income_status_warning(case), [])
        case["配偶者所得"] = {"2022": 9000000}
        self.assertEqual(review.income_status_warning(case), [])


def _oracle():
    try:
        from oracle import jidouteate
    except ImportError:
        return None
    return jidouteate


class OracleAgreementTest(unittest.TestCase):
    """review_documents vs the reference oracle on generated households, both sides of each effective date."""
    DATES = ["1902-12-21", "1902-12-22", "2022-09-30", "2022-10-01", "2023-12-03", "2023-12-04", "2024-01-31", "2024-04-30", "2024-05-01", "2024-09-30",
             "2024-10-01", "2024-10-31", "2025-03-31", "2025-04-01", "2026-04-01"]

    # 機能ID: 0270217
    def test_documents_agree_with_oracle(self):
        oracle = _oracle()
        if oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")
        n = 0
        for h in oracle.generate_households(60, seed=20241001):
            for d in self.DATES:
                try:
                    docs = oracle.required_documents(h, d)
                except oracle.OutOfDomain:
                    with self.assertRaises(core.OutOfDomain):
                        review.review_documents({"household": h, "submitted": []}, d)
                    continue
                for submitted in [docs, []] + [[x for x in docs if x != m] for m in docs]:
                    app = {"household": copy.deepcopy(h), "submitted": submitted}
                    n += 1
                    self.assertEqual(review.review_documents(app, d), oracle.check_application(app, d))
        self.assertGreater(n, 500)


if __name__ == "__main__":
    unittest.main()
