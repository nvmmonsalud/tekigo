"""Tests for 1.1 認定請求受付 (jidou_kit.intake). Offline, stdlib only, synthetic data only.

Cited tests use only data inside this SUT: `law_cases.json` (hand-derived table cases, copied from TK-2's
oracle/cases.py) and `applications/` (the generated 申請管理 samples). `OracleAgreementTest` additionally compares
the code with the reference oracle on generated households when the repository's `oracle` package is importable.
"""
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from jidou_kit import core, intake

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "law_cases.json").read_text(encoding="utf-8"))
SAMPLES = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "applications").glob("I*.json"))]


def household(employee=True, jan1=None, *births):
    return {"id": "T01", "children": [{"id": "c%d" % i, "birth_date": b} for i, b in enumerate(births, 1)],
            "income": {str(y): 3000000 for y in range(2020, 2027)}, "dependents": len(births),
            "elderly_dependents": 0, "claimant": {"employee": employee, "jan1_resident_here": jan1 or {}}}


class AmountTest(unittest.TestCase):
    # 機能ID: 0270201
    def test_hand_derived_amounts(self):
        """62 hand-derived households on both sides of 2024-10-01 (age bands, order, siblings, income limits)."""
        wrong = [(c["id"], intake.monthly_amount(c["household"], c["as_of"]), c["expected"])
                 for c in CASES["amount_cases"] if intake.monthly_amount(c["household"], c["as_of"]) != c["expected"]]
        self.assertEqual(wrong, [])

    # 機能ID: 0270201
    def test_third_child_rate_after_reform(self):
        """Post-reform: 1st and 2nd aged 3+ get 10,000; the 3rd counted child gets 30,000 (law.json)."""
        h = household(False, None, "2010-07-01", "2015-08-20", "2017-05-10")
        self.assertEqual(intake.monthly_amount(h, "2024-10-15"), 10000 + 10000 + 30000)
        self.assertEqual(intake.monthly_amount(h, "2024-09-15"), 10000 + 10000 + 15000)

    # 機能ID: 0270201
    def test_explain_marks_payable_and_rank(self):
        h = household(False, None, "2006-06-10", "2017-05-10")
        out = intake.explain(h, "2024-09-15")  # pre-reform: the 18-year-old is a 児童 but not payable (cap 15)
        self.assertEqual([(r["rank"], r["payable"]) for r in out["children"]], [(1, False), (2, True)])
        self.assertEqual(out["total"], intake.monthly_amount(h, "2024-09-15"))
        self.assertEqual(intake.explain(h, "2024-10-15")["children"][0]["payable"], True)

    # 機能ID: 0270201
    def test_out_of_domain_before_first_verified_entry(self):
        with self.assertRaises(core.OutOfDomain):
            intake.monthly_amount(household(False, None, "2017-05-10"), "2022-09-30")


class DocumentCheckTest(unittest.TestCase):
    # 機能ID: 0270203
    def test_hand_derived_intake_cases(self):
        """20 hand-derived applications: 10 accept, 10 hold with the exact missing document types."""
        wrong = [(c["id"], intake.check_application(c["application"], c["as_of"]), c["expected"])
                 for c in CASES["intake_cases"]
                 if intake.check_application(c["application"], c["as_of"]) != c["expected"]]
        self.assertEqual(wrong, [])

    # 機能ID: 0270203
    def test_hold_lists_every_missing_type_and_blocks_release(self):
        app = {"household": household(True, {"2024": False}, "2017-05-10"), "submitted": ["ninteiseikyusho"]}
        result = intake.check_application(app, "2024-10-15")
        self.assertEqual(result, {"status": "hold", "missing": ["health_insurance_proof", "income_certificate"]})
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202410150099", {"請求年月日": "2024-10-15"})
        hold = ledger.register_hold("SYN202410150099", "2024-10-15", "書類不備", result["missing"], "2024-10-15")
        self.assertEqual([d["提出状況"] for d in hold["不備書類種別"]], ["未提出", "未提出"])
        self.assertEqual(ledger.get_claim("SYN202410150099")["status"], intake.STATUS_HOLD)
        with self.assertRaises(ValueError):  # no release while a defect remains
            ledger.release_hold("SYN202410150099", "2024-10-20")
        self.assertEqual(ledger.record_reminder("SYN202410150099", "2024-11-15"), ["2024-11-15"])
        ledger.record_submission("SYN202410150099", "health_insurance_proof", "2024-11-20")
        self.assertEqual(ledger.get_claim("SYN202410150099")["status"], intake.STATUS_HOLD)
        released = ledger.record_submission("SYN202410150099", "income_certificate", "2024-11-25")
        self.assertEqual(released["解除日"], "2024-11-25")
        self.assertEqual(ledger.get_claim("SYN202410150099")["status"], intake.STATUS_REVIEW)

    # 機能ID: 0270203
    def test_second_hold_cannot_erase_an_outstanding_defect(self):
        """NVM-337 F1: a replacement hold must not drop an unsubmitted 不備書類; a released hold stays as history."""
        no = "SYN202410150098"
        app = {"household": household(True, {"2024": False}, "2017-05-10"), "submitted": ["ninteiseikyusho"]}
        missing = intake.check_application(app, "2024-10-15")["missing"]
        self.assertEqual(missing, ["health_insurance_proof", "income_certificate"])
        ledger = intake.IntakeLedger()
        ledger.register_claim(no, {"請求年月日": "2024-10-15"})
        ledger.register_hold(no, "2024-10-15", "書類不備", missing, "2024-10-15")
        with self.assertRaises(ValueError):  # a second active hold is rejected, not a silent replacement
            ledger.register_hold(no, "2024-10-16", "書類不備", ["income_certificate"], "2024-10-16")
        ledger.record_submission(no, "income_certificate", "2024-10-20")
        record = ledger.get_claim(no)
        self.assertEqual(record["status"], intake.STATUS_HOLD)
        self.assertIsNone(record["hold"]["解除日"])
        self.assertEqual({d["type"]: d["提出状況"] for d in record["hold"]["不備書類種別"]},
                         {"health_insurance_proof": "未提出", "income_certificate": "提出済"})
        self.assertEqual(ledger.hold_list(), [{"受付番号": no, "返戻保留日": "2024-10-15",
                                               "不備書類種別": ["health_insurance_proof"]}])
        first = ledger.record_submission(no, "health_insurance_proof", "2024-10-25")
        self.assertEqual(ledger.get_claim(no)["status"], intake.STATUS_REVIEW)
        ledger.register_hold(no, "2024-11-01", "書類不備", ["kakuninsho"], "2024-11-01")  # after release: allowed
        self.assertEqual(ledger.get_claim(no)["status"], intake.STATUS_HOLD)
        self.assertIn(first, [h["before"] for h in ledger.history if h["change"] == "hold"])

    # 機能ID: 0270203
    def test_income_certificate_year_switches_in_may(self):
        jan1 = {"2023": False, "2024": True}
        app = {"household": household(False, jan1, "2017-05-10"), "submitted": ["ninteiseikyusho"]}
        self.assertEqual(intake.check_application(app, "2024-04-30")["missing"], ["income_certificate"])
        self.assertEqual(intake.check_application(app, "2024-05-01")["missing"], [])

    # 機能ID: 0270203
    def test_rejects_malformed_input(self):
        with self.assertRaises(ValueError):
            intake.check_application({"household": household(), "submitted": "ninteiseikyusho"}, "2024-10-15")


class EnvelopeTest(unittest.TestCase):
    # 機能ID: 0270202
    # 機能ID: 0270203
    # 機能ID: 0270396
    def test_generated_samples(self):
        """All 20 申請管理 samples: response equals the contract's expected; holds get registered and a notice."""
        self.assertEqual(len(SAMPLES), 20)
        for sample in SAMPLES:
            response, ledger = intake.process_envelope(sample["request"])
            self.assertEqual(response, sample["expected"], sample["case"])
            record = ledger.get_claim(sample["request"]["shinsei"]["受付番号"])
            self.assertEqual(record["claim"]["申請方法"], "オンライン")
            if response["status"] == "hold":
                self.assertEqual(record["status"], intake.STATUS_HOLD)
                self.assertEqual([d["type"] for d in record["hold"]["不備書類種別"]], response["missing"])
                self.assertIn("返戻・保留 通知書", record["notices"][0])
            else:
                self.assertEqual(response["shinsei_status"], "完了")
                self.assertIsNone(record["hold"])
                self.assertEqual(record["status"], intake.STATUS_REVIEW)

    # 機能ID: 0270202
    def test_import_online_application(self):
        ledger = intake.IntakeLedger()
        receipt, application, as_of = intake.import_online_application(ledger, SAMPLES[0]["request"])
        self.assertEqual(receipt, SAMPLES[0]["request"]["shinsei"]["受付番号"])
        self.assertEqual(as_of, SAMPLES[0]["request"]["shinsei"]["形式審査年月日"])
        self.assertEqual(ledger.get_claim(receipt)["claim"]["household"], application["household"])

    # 機能ID: 0270202
    def test_import_rejects_off_contract_envelopes(self):
        bad = []
        base = SAMPLES[0]["request"]
        extra = json.loads(json.dumps(base)); extra["shinsei"]["氏名"] = "x"; bad.append(extra)
        real = json.loads(json.dumps(base)); real["shinsei"]["市区町村コード"] = "131016"; bad.append(real)
        top = json.loads(json.dumps(base)); top["status"] = "完了"; bad.append(top)
        gone = json.loads(json.dumps(base)); del gone["shinsei"]["形式審査年月日"]; bad.append(gone)
        for envelope in bad:
            with self.assertRaises(core.EnvelopeError):
                intake.import_online_application(intake.IntakeLedger(), envelope)


class NoticeTest(unittest.TestCase):
    def _hold(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202410150002", {"請求年月日": "2024-10-15"})
        return ledger, ledger.register_hold("SYN202410150002", "2024-10-15", "書類不備",
                                            ["health_insurance_proof"], "2024-10-15")

    # 機能ID: 0270396
    def test_hold_notice_lists_missing_documents(self):
        """v2.0 form 「児童手当　関係書類 返戻・保留 通知書」: printed for a defect, listing every missing type."""
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202410150002", {"請求年月日": "2024-10-15"})
        app = {"household": household(True, {"2024": True}, "2017-05-10"), "submitted": ["ninteiseikyusho"]}
        text = intake.issue_hold_notice(ledger, "SYN202410150002", app, "2024-10-15")
        self.assertIsNotNone(text)
        self.assertTrue(text.startswith("児童手当　関係書類 返戻・保留 通知書"))
        self.assertNotIn("特例給付", text)
        self.assertIn("health_insurance_proof", text)
        self.assertIn(core.document_label("health_insurance_proof", "2024-10-15"), text)
        self.assertEqual(text, intake.render_hold_notice(ledger.get_claim("SYN202410150002")["hold"]))
        self.assertEqual(ledger.get_claim("SYN202410150002")["status"], intake.STATUS_HOLD)

    # 機能ID: 0270209
    def test_hold_info_output_at_registration(self):
        _, hold = self._hold()
        text = intake.render_hold_info(hold)
        self.assertIn("関係書類返戻・保留情報", text)
        self.assertIn("不備書類種別: health_insurance_proof 提出状況: 未提出", text)


class FifteenDayRuleTest(unittest.TestCase):
    # 機能ID: 0270199
    def test_within_and_after_15_days(self):
        inside = intake.judge_15day_rule("2024-10-20", "2024-11-04")
        self.assertEqual((inside["automatic"], inside["applies"], inside["payment_start"]), (True, True, "2024-11"))
        late = intake.judge_15day_rule("2024-10-20", "2024-11-05")
        self.assertEqual((late["automatic"], late["applies"], late["payment_start"]), (False, False, "2024-12"))
        self.assertEqual(inside["deadline"], "2024-11-04")

    # 機能ID: 0270199
    def test_manual_override(self):
        forced = intake.judge_15day_rule("2024-10-20", "2024-11-10", manual=True)
        self.assertEqual((forced["automatic"], forced["applies"], forced["manual"]), (False, True, True))
        self.assertEqual(forced["payment_start"], "2024-11")
        with self.assertRaises(ValueError):
            intake.judge_15day_rule("2024-10-20", "2024-10-19")


class DatesTest(unittest.TestCase):
    # 機能ID: 0270200
    def test_retroactive_registration_and_correction(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202412010001", {"請求年月日": "2024-12-01"})
        dates = ledger.set_dates("SYN202412010001", "2024-10-20", "2024-11-01", registered_on="2024-12-01")
        self.assertEqual(dates["15日特例"]["applies"], True)
        with self.assertRaises(ValueError):  # a correction needs a reason
            ledger.set_dates("SYN202412010001", "2024-10-20", "2024-11-10", registered_on="2024-12-02")
        fixed = ledger.set_dates("SYN202412010001", "2024-10-20", "2024-11-10", registered_on="2024-12-02",
                                 reason="提出日の誤登録")
        self.assertEqual((fixed["修正事由"], fixed["15日特例"]["applies"]), ("提出日の誤登録", False))
        self.assertEqual(len(ledger.history), 2)
        with self.assertRaises(ValueError):  # not in the future
            ledger.set_dates("SYN202412010001", "2024-12-05", "2024-12-05", registered_on="2024-12-02", reason="x")


class ClaimTest(unittest.TestCase):
    # 機能ID: 0270394
    def test_register_update_inquire_delete(self):
        ledger = intake.IntakeLedger()
        rec = ledger.register_claim("SYN202410150010", {"請求年月日": "2024-10-15", "請求事由": "出生",
                                                        "申請方法": "窓口"})
        self.assertEqual(rec["status"], intake.STATUS_CLAIMED)
        with self.assertRaises(ValueError):
            ledger.register_claim("SYN202410150010", {})
        ledger.update_claim("SYN202410150010", {"請求事由": "転入"})
        self.assertEqual(ledger.get_claim("SYN202410150010")["claim"]["請求事由"], "転入")
        with self.assertRaises(ValueError):
            ledger.update_claim("SYN202410150010", {"未定義": 1})
        ledger.delete_claim("SYN202410150010")
        with self.assertRaises(KeyError):
            ledger.get_claim("SYN202410150010")

    # 機能ID: 0270394
    def test_juki_linked_fields_are_not_edited(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202410150011", {"請求年月日": "2024-10-15"}, juki_linked=True)
        with self.assertRaises(ValueError):
            ledger.update_claim("SYN202410150011", {"児童": [{"id": "c1"}]})
        ledger.update_claim("SYN202410150011", {"年金種別": "厚生年金"})
        self.assertEqual(ledger.get_claim("SYN202410150011")["claim"]["年金種別"], "厚生年金")


class WithdrawTest(unittest.TestCase):
    # 機能ID: 0270210
    def test_withdrawal_registration(self):
        ledger = intake.IntakeLedger()
        ledger.register_claim("SYN202410150012", {"請求年月日": "2024-10-15"})
        out = ledger.withdraw("SYN202410150012", "2024-10-20", "申請者の申出")
        self.assertEqual(out, {"申請取下げ登録日": "2024-10-20", "申請取下げ事由": "申請者の申出"})
        self.assertEqual(ledger.get_claim("SYN202410150012")["status"], intake.STATUS_WITHDRAWN)
        with self.assertRaises(ValueError):
            ledger.withdraw("SYN202410150012", "2024-10-21", "再度")
        with self.assertRaises(ValueError):
            ledger.register_hold("SYN202410150012", "2024-10-22", "書類不備", ["kakuninsho"], "2024-10-22")


    # 機能ID: 0270203
    # 機能ID: 0270210
    def test_withdraw_while_held_is_terminal(self):
        """NVM-337 F2: after 取下げ no submission, release, reminder or letter may move the claim back to 審査中."""
        no = "SYN202410150097"
        app = {"household": household(True, {"2024": False}, "2017-05-10"), "submitted": ["ninteiseikyusho"]}
        missing = intake.check_application(app, "2024-10-15")["missing"]
        self.assertEqual(missing, ["health_insurance_proof", "income_certificate"])
        ledger = intake.IntakeLedger()
        ledger.register_claim(no, {"請求年月日": "2024-10-15"})
        ledger.register_hold(no, "2024-10-15", "書類不備", missing, "2024-10-15")
        ledger.record_submission(no, "income_certificate", "2024-10-18")
        ledger.withdraw(no, "2024-10-20", "申請者の申出")
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            ledger.record_submission(no, "health_insurance_proof", "2024-10-25")
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            ledger.release_hold(no, "2024-10-26")
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            ledger.record_reminder(no, "2024-11-15")
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            ledger.render_shortage_letter(no, "2024-11-15")
        record = ledger.get_claim(no)
        self.assertEqual(record["status"], intake.STATUS_WITHDRAWN)
        self.assertEqual(record["withdrawal"], {"申請取下げ登録日": "2024-10-20", "申請取下げ事由": "申請者の申出"})
        self.assertIsNone(record["hold"]["解除日"])  # the hold is kept as history, never released into review
        self.assertEqual(record["letters"], [])
        self.assertEqual(ledger.hold_list(), [])
        self.assertEqual(ledger.letters_due("2025-01-15", [1, 2]), [])


class ListsAndLettersTest(unittest.TestCase):
    def setUp(self):
        self.ledger = intake.IntakeLedger()
        for sample in SAMPLES[:4]:  # I01 accept, I02 hold, I03 hold, I04 accept
            intake.process_envelope(sample["request"], self.ledger)
        self.held = [s["request"]["shinsei"]["受付番号"] for s in SAMPLES[:4] if s["expected"]["status"] == "hold"]

    # 機能ID: 0270197
    def test_claimant_list(self):
        rows = self.ledger.claimant_list().splitlines()
        self.assertEqual(rows[0], "受付番号,請求年月日,請求事由,申請方法")
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r.endswith(",オンライン") for r in rows[1:]))

    # 機能ID: 0270395
    def test_status_list(self):
        statuses = {r["受付番号"]: r["status"] for r in self.ledger.status_list()}
        self.assertEqual(sorted(n for n, s in statuses.items() if s == intake.STATUS_HOLD), sorted(self.held))
        self.assertEqual(sorted(n for n, s in statuses.items() if s == intake.STATUS_REVIEW),
                         sorted(set(statuses) - set(self.held)))
        self.assertEqual(len(statuses), 4)

    # 機能ID: 0270205
    def test_hold_list(self):
        rows = self.ledger.hold_list()
        self.assertEqual([r["受付番号"] for r in rows], sorted(self.held))
        self.assertTrue(all(r["不備書類種別"] for r in rows))

    # 機能ID: 0270206
    def test_shortage_letter(self):
        text = self.ledger.render_shortage_letter(self.held[0], "2024-11-15")
        self.assertTrue(text.startswith("不足書類等の提出について（第1回）"))
        self.assertIn(self.held[0], text)

    # 機能ID: 0270207
    def test_letters_due_on_a_city_schedule(self):
        first = self.held[0]
        hold_date = date.fromisoformat(self.ledger.get_claim(first)["hold"]["返戻保留日"])
        one_month = (hold_date.replace(day=1) + timedelta(days=32)).replace(day=hold_date.day).isoformat()
        self.assertEqual(self.ledger.letters_due((hold_date + timedelta(days=1)).isoformat(), [1, 2]), [])
        due = {r["受付番号"]: r for r in self.ledger.letters_due(one_month, [1, 2])}
        self.assertEqual(due[first]["回"], 1)
        self.assertEqual(due[first]["申請書類提出期限日"], one_month)
        self.ledger.render_shortage_letter(first, one_month)
        self.assertNotIn(first, {r["受付番号"] for r in self.ledger.letters_due(one_month, [1, 2])})
        self.ledger.render_shortage_letter(first, one_month)  # any number of re-issues
        self.assertNotIn(first, {r["受付番号"] for r in self.ledger.letters_due("2030-01-01", [1, 2])})

    # 機能ID: 0270208
    def test_hold_period_and_notice_count(self):
        first = self.held[0]
        start = date.fromisoformat(self.ledger.get_claim(first)["hold"]["返戻保留日"])
        self.ledger.render_shortage_letter(first, (start + timedelta(days=30)).isoformat())
        summary = self.ledger.hold_summary(first, (start + timedelta(days=40)).isoformat())
        self.assertEqual((summary["保留日数"], summary["通知回数"], summary["解除"]), (40, 1, False))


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
    DATES = ["2022-10-01", "2023-03-31", "2023-04-01", "2023-12-03", "2023-12-04", "2024-01-31", "2024-04-30",
             "2024-05-01", "2024-09-01", "2024-09-30", "2024-10-01", "2024-10-31", "2025-03-31", "2025-04-01",
             "2026-04-01"]

    def setUp(self):
        self.oracle = _oracle()
        if self.oracle is None:
            self.skipTest("oracle package not importable (run from the repository checkout)")
        self.households = self.oracle.generate_households(60, seed=20241001)

    # 機能ID: 0270201
    def test_amounts_agree_with_oracle(self):
        n = 0
        for h in self.households:
            for d in self.DATES:
                try:
                    expected = self.oracle.explain(h, d)
                except self.oracle.OutOfDomain:
                    continue
                n += 1
                self.assertEqual(intake.explain(h, d), expected, (h["id"], d))
                self.assertEqual(intake.monthly_amount(h, d), self.oracle.monthly_amount(h, d), (h["id"], d))
        self.assertGreater(n, 500)

    # 機能ID: 0270203
    def test_documents_agree_with_oracle(self):
        n = 0
        for h in self.households:
            for d in self.DATES:
                try:
                    docs = self.oracle.required_documents(h, d)
                except self.oracle.OutOfDomain:
                    with self.assertRaises(core.OutOfDomain):
                        intake.check_application({"household": h, "submitted": []}, d)
                    continue
                for submitted in [docs, []] + [[x for x in docs if x != m] for m in docs]:
                    app = {"household": h, "submitted": submitted}
                    n += 1
                    self.assertEqual(intake.check_application(app, d), self.oracle.check_application(app, d))
        self.assertGreater(n, 500)


if __name__ == "__main__":
    unittest.main()
