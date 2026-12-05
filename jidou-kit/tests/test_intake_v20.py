"""v2.0 tests for 1.1 認定請求受付 (jidou_kit.intake). Offline, stdlib only, synthetic data only.

Expected values are hand-derived from `law.json` (worked in the comments) on both sides of each effective date:
2022-10-01 (first verified entry), 2023-12-04 (`required_documents`) and 2024-10-01 (the reform). 住民基本台帳
records are synthetic placeholders (SYN…) handed in by a fake link; nothing here is personal data.
"""
import json
import sys
import unittest
from pathlib import Path

from jidou_kit import core, intake

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "law_cases.json").read_text(encoding="utf-8"))
INCOME = {str(y): 3000000 for y in range(2020, 2027)}  # far under every pre-reform limit (6,220,000 + …)


def child(cid, birth, **flags):
    return dict({"id": cid, "birth_date": birth}, **flags)


def household(children, employee=False, jan1=None):
    return {"id": "V20", "children": children, "income": dict(INCOME), "dependents": len(children),
            "elderly_dependents": 0, "claimant": {"employee": employee, "jan1_resident_here": jan1 or {}}}


# c1 born 2008-06-10: age 15 reached 2023-06-09 -> payable (cap 15) until 2024-03-31; 児童 (cap 18) until 2027-03-31.
# c2 born 2017-05-10: 3..12 band. c3 born 2022-01-15: under 3 until age 3 is reached on 2025-01-14.
CAP_HOUSEHOLD = household([child("c1", "2008-06-10"), child("c2", "2017-05-10"), child("c3", "2022-01-15")])
# s0 born 2005-05-01: age 18 reached 2023-04-30 -> no longer a 児童 after 2024-03-31; the sibling window (cap 22)
# runs to 2028-03-31. c2 born 2015-08-20, c3 born 2017-05-10: both in the 3..12 band.
EMPLOYEE_APP = {"household": household([child("c1", "2017-05-10")], True, {"2023": True}),
                "submitted": ["ninteiseikyusho"]}
SIBLING = [child("s0", "2005-05-01", supported=True, in_care=False), child("c2", "2015-08-20"),
           child("c3", "2017-05-10")]


class ReformBoundaryTest(unittest.TestCase):
    # 機能ID: 0270201
    def test_age_cap_and_third_child_on_the_reform_day(self):
        """2024-09-30 (pre): c1 rank 1 is a 児童 but not payable; c2 rank 2 10,000; c3 rank 3 under 3 15,000 = 25,000.
        2024-10-01 (post): c1 payable 10,000; c2 10,000; c3 is the 3rd counted child 30,000 = 50,000."""
        self.assertEqual(intake.monthly_amount(CAP_HOUSEHOLD, "2024-09-30"), 25000)
        self.assertEqual(intake.monthly_amount(CAP_HOUSEHOLD, "2024-10-01"), 50000)
        rows = intake.explain(CAP_HOUSEHOLD, "2024-10-01")["children"]
        self.assertEqual([(r["id"], r["rank"], r["payable"], r["amount"]) for r in rows],
                         [("c1", 1, True, 10000), ("c2", 2, True, 10000), ("c3", 3, True, 30000)])

    # 機能ID: 0270201
    def test_supported_older_sibling_counted_only_from_the_reform(self):
        """2024-09-30: s0 (19) not counted; c2, c3 ranks 1, 2 -> 20,000. 2024-10-01: s0 counted rank 1 (not paid),
        c2 rank 2 10,000, c3 rank 3 30,000 -> 40,000. Without 監護相当・生計費の負担 (supported) s0 never counts."""
        h = household(SIBLING)
        self.assertEqual(intake.monthly_amount(h, "2024-09-30"), 20000)
        self.assertEqual(intake.monthly_amount(h, "2024-10-01"), 40000)
        unsupported = household([dict(SIBLING[0], supported=False)] + SIBLING[1:])
        self.assertEqual(intake.monthly_amount(unsupported, "2024-10-01"), 20000)

    # 機能ID: 0270201
    def test_first_verified_day(self):
        """2022-10-01 is the first verified table: c2 (5) 10,000 + c3 (0) 15,000; c1 (14) 10,000 -> 35,000."""
        self.assertEqual(intake.monthly_amount(CAP_HOUSEHOLD, "2022-10-01"), 35000)

    # 機能ID: 0270201
    def test_day_before_first_verified_day_is_out_of_domain(self):
        """Not in mapping.json: under the prover's sabotage the entrypoint cannot raise OutOfDomain (an error)."""
        with self.assertRaises(core.OutOfDomain):
            intake.monthly_amount(CAP_HOUSEHOLD, "2022-09-30")


class DocumentBoundaryTest(unittest.TestCase):
    # 機能ID: 0270203
    def test_first_verified_document_list(self):
        """2023-12-04 is the first verified list: an employee needs the health insurance proof."""
        self.assertEqual(intake.check_application(EMPLOYEE_APP, "2023-12-04"),
                         {"status": "hold", "missing": ["health_insurance_proof"]})

    # 機能ID: 0270203
    def test_day_before_first_verified_list_is_out_of_domain(self):
        """Not in mapping.json: under the prover's sabotage the entrypoint cannot raise OutOfDomain (an error)."""
        with self.assertRaises(core.OutOfDomain):
            intake.check_application(EMPLOYEE_APP, "2023-12-03")

    # 機能ID: 0270203
    def test_kakuninsho_from_the_reform_day(self):
        """The 確認書 for a supported 19-year-old sibling exists from 2024-10-01 only."""
        app = {"household": household(SIBLING, False, {"2024": True}), "submitted": ["ninteiseikyusho"]}
        self.assertEqual(intake.check_application(app, "2024-09-30"), {"status": "accept", "missing": []})
        self.assertEqual(intake.check_application(app, "2024-10-01"), {"status": "hold", "missing": ["kakuninsho"]})
        app["submitted"] = ["ninteiseikyusho", "kakuninsho"]
        self.assertEqual(intake.check_application(app, "2024-10-01"), {"status": "accept", "missing": []})

    # 機能ID: 0270203
    def test_health_insurance_label_switches_on_the_reform_day(self):
        app = {"household": household([child("c1", "2017-05-10")], True, {"2024": True}),
               "submitted": ["ninteiseikyusho"]}
        for day, label in (("2024-09-30", "健康保険被保険者証の写しなど"),
                           ("2024-10-01", "健康保険証利用登録がされたマイナンバーカード、健康保険の資格証明書、年金加入証明書の写しなど")):
            result = intake.check_application(app, day)
            self.assertEqual(result["missing"], ["health_insurance_proof"])
            self.assertEqual(core.document_label("health_insurance_proof", day), label)


class HoldNoticeTest(unittest.TestCase):
    # 機能ID: 0270396
    def test_notice_check_hand_derived_cases(self):
        """The check behind the notice equals the 20 hand-derived intake cases (10 accept, 10 hold)."""
        wrong = [c["id"] for c in CASES["intake_cases"]
                 if intake.notice_check(c["application"], c["as_of"]) != c["expected"]]
        self.assertEqual(wrong, [])

    # 機能ID: 0270396
    def test_notice_only_on_a_defect(self):
        ledger = intake.IntakeLedger()
        for no in ("SYN202410010001", "SYN202410010002"):
            ledger.register_claim(no, {"請求年月日": "2024-10-01"})
        held = {"household": household(SIBLING, False, {"2024": True}), "submitted": ["ninteiseikyusho"]}
        text = intake.issue_hold_notice(ledger, "SYN202410010001", held, "2024-10-01")
        self.assertIsNotNone(text)
        self.assertIn("・監護相当・生計費の負担についての確認書（kakuninsho）", text.splitlines())
        self.assertEqual(ledger.get_claim("SYN202410010001")["status"], intake.STATUS_HOLD)
        complete = dict(held, submitted=["ninteiseikyusho", "kakuninsho"])
        self.assertIsNone(intake.issue_hold_notice(ledger, "SYN202410010002", complete, "2024-10-01"))
        self.assertEqual(ledger.get_claim("SYN202410010002")["status"], intake.STATUS_CLAIMED)


class StatusListTest(unittest.TestCase):
    # 機能ID: 0270395
    def test_every_status_listed_and_output(self):
        ledger = intake.IntakeLedger()
        for no in ("SYN202410150001", "SYN202410150002", "SYN202410150003", "SYN202410150004",
                   "SYN202410150005", "SYN202410150006"):
            ledger.register_claim(no, {"請求年月日": "2024-10-15"})
        complete = {"household": household([child("c1", "2017-05-10")], False, {"2024": True}),
                    "submitted": ["ninteiseikyusho"]}
        defect = dict(complete, household=household([child("c1", "2017-05-10")], True, {"2024": True}))
        for no in ("SYN202410150002", "SYN202410150003", "SYN202410150004"):
            self.assertIsNone(intake.issue_hold_notice(ledger, no, complete, "2024-10-15"))
            ledger.start_review(no)
        self.assertIsNotNone(intake.issue_hold_notice(ledger, "SYN202410150005", defect, "2024-10-15"))
        ledger.record_decision("SYN202410150003", intake.STATUS_APPROVED, "2024-10-20")
        ledger.record_decision("SYN202410150004", intake.STATUS_REJECTED, "2024-10-21")
        ledger.withdraw("SYN202410150006", "2024-10-16", "申請者の申出")
        with self.assertRaises(ValueError):  # no 認定 while a defect remains
            ledger.record_decision("SYN202410150005", intake.STATUS_APPROVED, "2024-10-20")
        with self.assertRaises(ValueError):  # nor before the formal check
            ledger.record_decision("SYN202410150001", intake.STATUS_APPROVED, "2024-10-20")
        self.assertEqual([r["status"] for r in ledger.status_list()],
                         ["請求中", "審査中", "認定済み", "却下", "認定保留", "取下げ"])
        self.assertEqual([r["受付番号"] for r in ledger.status_list(intake.STATUS_HOLD)], ["SYN202410150005"])
        lines = ledger.render_status_list().splitlines()
        self.assertEqual(lines[0], "受付番号,請求年月日,審査状況")
        self.assertEqual(lines[3], "SYN202410150003,2024-10-15,認定済み")
        self.assertEqual(len(lines), 7)


def _juki_record(birth="1990-04-02"):
    return {"氏名": "SYN氏名01", "生年月日": birth, "住所": "SYN住所01", "個人番号": "SYN000000000001"}


class ClaimFormTest(unittest.TestCase):
    # 機能ID: 0270393
    def test_form_prints_the_parameterised_items(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202404010001", {"請求年月日": "2024-04-01"})
        # Born 1990-04-02: age 34 is reached on 2024-04-01 (the day before the birthday).
        text = ledger.render_claim_form("SYN202404010001", _juki_record(), "2024-04-01")
        self.assertEqual(text.splitlines(), ["児童手当　認定請求書", "受付番号: SYN202404010001", "氏名: SYN氏名01",
                                             "年齢: 34歳", "生年月日: 1990-04-02", "住所: SYN住所01"])
        before = ledger.render_claim_form("SYN202404010001", _juki_record(), "2024-03-31", ("年齢",))
        self.assertEqual(before.splitlines()[2:], ["年齢: 33歳"])
        self.assertNotIn("SYN000000000001", text)  # 個人番号 is never printed
        only = ledger.render_claim_form("SYN202404010001", _juki_record(), "2024-04-01", ("住所", "氏名"))
        self.assertEqual(only.splitlines()[2:], ["住所: SYN住所01", "氏名: SYN氏名01"])
        new_year = ledger.render_claim_form("SYN202404010001", _juki_record("2000-01-01"), "2009-12-31", ("年齢",))
        self.assertEqual(new_year.splitlines()[2:], ["年齢: 10歳"])
        with self.assertRaises(ValueError):
            ledger.render_claim_form("SYN202404010001", _juki_record(), "2024-04-01", ("個人番号",))

    # 機能ID: 0270393
    # 機能ID: 0270397
    def test_facility_form_for_facility_claimants(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202404010002", {"請求年月日": "2024-04-01"})
        ledger.set_category("SYN202404010002", "5", "2024-04-01")
        text = ledger.render_claim_form("SYN202404010002", _juki_record(), "2024-04-01", ("氏名",))
        self.assertEqual(text.splitlines()[0], "児童手当　認定請求書（施設等受給者用）")


class CategoryTest(unittest.TestCase):
    # 機能ID: 0270397
    def test_categories_registered_listed_and_cleared(self):
        ledger = intake.IntakeLedger()
        for no in ("SYN202410150001", "SYN202410150002"):
            ledger.register_claim(no, {"請求年月日": "2024-10-15"})
        self.assertEqual(sorted(intake.SPECIAL_CATEGORIES), ["1", "2", "3", "4", "5"])
        rows = ledger.set_category("SYN202410150001", "3", "2024-10-15")
        self.assertEqual(rows, [{"区分": "3", "名称": intake.SPECIAL_CATEGORIES["3"], "登録日": "2024-10-15"}])
        ledger.set_category("SYN202410150001", "1", "2024-10-16")
        ledger.set_category("SYN202410150002", "3", "2024-10-16")
        self.assertEqual([c["区分"] for c in ledger.get_claim("SYN202410150001")["区分"]], ["1", "3"])
        self.assertEqual(ledger.claims_in_category("3"), ["SYN202410150001", "SYN202410150002"])
        with self.assertRaises(ValueError):
            ledger.set_category("SYN202410150001", "3", "2024-10-17")
        with self.assertRaises(ValueError):
            ledger.set_category("SYN202410150001", "6", "2024-10-17")
        ledger.clear_category("SYN202410150001", "3")
        self.assertEqual(ledger.claims_in_category("3"), ["SYN202410150002"])
        with self.assertRaises(ValueError):
            ledger.clear_category("SYN202410150001", "3")


def fake_juki(kind, key):
    """The 住民基本台帳 link: synthetic records only. Every record also carries a 個人番号 that must be dropped."""
    data = {
        ("転出証明書情報", "T001"): {"番号": "T001", "氏名": "SYN氏名01", "生年月日": "1990-04-02", "続柄": "世帯主",
                                  "従前の住所": "SYN前住所01", "転出先住所": "SYN新住所01",
                                  "異動予定年月日": "2024-11-01", "個人番号": "SYN000000000001", "本籍": "SYN本籍"},
        ("転出証明書情報", "T002"): {"番号": "T002", "氏名": "SYN氏名02", "生年月日": "2017-05-10", "続柄": "子",
                                  "従前の住所": "SYN前住所01", "転出先住所": "SYN新住所01",
                                  "異動予定年月日": "2024-11-01", "個人番号": "SYN000000000002"},
        ("転入予約情報", "R001"): {"番号": "R001", "氏名": "SYN氏名03", "新住所": "SYN新住所02",
                               "異動予定年月日": "2024-12-01", "個人番号": "SYN000000000003"},
        ("転居予約情報", "R002"): {"番号": "R002", "氏名": "SYN氏名01", "新住所": "SYN新住所03",
                               "異動予定年月日": "2025-01-10"},
    }
    return data.get((kind, key))


class MoveInfoTest(unittest.TestCase):
    # 機能ID: 0270365
    def test_fetch_tenshutsu_before_tennyu(self):
        ledger = intake.IntakeLedger()
        row = ledger.fetch_tenshutsu(fake_juki, "T001", "2024-10-20", moved_in_on="2024-11-01")
        self.assertEqual(row, {"種別": "転出証明書情報", "key": "T001", "取得日": "2024-10-20", "番号": "T001",
                               "氏名": "SYN氏名01", "生年月日": "1990-04-02", "続柄": "世帯主",
                               "従前の住所": "SYN前住所01", "転出先住所": "SYN新住所01", "異動予定年月日": "2024-11-01"})
        self.assertNotIn("個人番号", row)
        self.assertNotIn("SYN000000000001", json.dumps(ledger.moves, ensure_ascii=False))
        with self.assertRaises(ValueError):  # after the 転入 it is too late
            ledger.fetch_tenshutsu(fake_juki, "T002", "2024-11-01", moved_in_on="2024-11-01")
        with self.assertRaises(ValueError):  # not in 住民基本台帳
            ledger.fetch_tenshutsu(fake_juki, "T999", "2024-10-20")
        with self.assertRaises(ValueError):  # fetched once
            ledger.fetch_tenshutsu(fake_juki, "T001", "2024-10-21")

    # 機能ID: 0270368
    def test_search_by_data_items_and_output(self):
        ledger = intake.IntakeLedger()
        ledger.fetch_tenshutsu(fake_juki, "T001", "2024-10-20")
        ledger.fetch_tenshutsu(fake_juki, "T002", "2024-10-20")
        ledger.fetch_reservation(fake_juki, "転入予約情報", "R001", "2024-11-20")
        ledger.fetch_reservation(fake_juki, "転居予約情報", "R002", "2024-12-20")
        self.assertEqual([r["key"] for r in ledger.search_moves(氏名="SYN氏名01")], ["T001", "R002"])
        self.assertEqual([r["key"] for r in ledger.search_moves(種別="転出証明書情報")], ["T001", "T002"])
        self.assertEqual([r["key"] for r in ledger.search_moves(異動予定年月日=("2024-11-15", "2025-01-10"))],
                         ["R001", "R002"])  # 種別 order: 転入 < 転出 < 転居
        self.assertEqual(ledger.search_moves(転出先住所="SYN新住所01", 続柄="子")[0]["key"], "T002")
        self.assertEqual(ledger.search_moves(氏名="SYN氏名99"), [])
        with self.assertRaises(ValueError):
            ledger.search_moves(個人番号="SYN000000000001")
        with self.assertRaises(ValueError):
            ledger.fetch_reservation(fake_juki, "転出証明書情報", "T001", "2024-10-20")
        csv = ledger.render_moves(ledger.search_moves(種別="転入予約情報")).splitlines()
        self.assertEqual(csv[0].split(",")[:4], ["種別", "key", "取得日", "番号"])
        self.assertTrue(csv[1].startswith("転入予約情報,R001,2024-11-20,R001,SYN氏名03"))
        self.assertEqual(len(csv), 2)


def _oracle():
    root = str(HERE.parents[1])
    if root not in sys.path:
        sys.path.append(root)
    try:
        from oracle import jidouteate
    except ImportError:
        return None
    return jidouteate


class NoticeOracleAgreementTest(unittest.TestCase):
    """notice_check vs the reference oracle on generated households, both sides of each effective date."""
    DATES = ["2023-12-03", "2023-12-04", "2024-04-30", "2024-05-01", "2024-09-30", "2024-10-01", "2025-04-01",
             "2026-04-01"]

    # 機能ID: 0270396
    def test_notice_check_agrees_with_oracle(self):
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
                        intake.notice_check({"household": h, "submitted": []}, d)
                    continue
                for submitted in [docs, []] + [[x for x in docs if x != m] for m in docs]:
                    app = {"household": h, "submitted": submitted}
                    n += 1
                    self.assertEqual(intake.notice_check(app, d), oracle.check_application(app, d))
        self.assertGreater(n, 300)


if __name__ == "__main__":
    unittest.main()
