"""Tests for the 窓口 (jidou_kit.app): one front door, every adopted mapped function, nothing else.

Everything here goes through `Madoguchi.dispatch` with JSON-shaped requests only. Offline, stdlib only, synthetic data.
Expected amounts are hand-derived from law.json (post-2024-10 table: 3歳以上 10,000, 第3子以降 30,000; no income limit).
"""
import json
import unittest
from pathlib import Path

from jidou_kit import app

HERE = Path(__file__).resolve().parent
SUT = HERE.parent


def envelope(name):
    return json.loads((HERE / "applications" / name).read_text(encoding="utf-8"))["request"]


class Window:
    """A Madoguchi plus a JSON round trip on every request and response (the wire is JSON)."""

    def __init__(self, test):
        self.test, self.m = test, app.Madoguchi()

    def raw(self, op, **args):
        reply = self.m.dispatch(json.loads(json.dumps({"op": op, "args": args}, ensure_ascii=False)))
        return json.loads(json.dumps(reply, ensure_ascii=False))

    def __call__(self, op, **args):
        reply = self.raw(op, **args)
        self.test.assertTrue(reply["ok"], "%s: %s" % (op, reply))
        return reply["result"]


KAKUNINSHO = {"occupation": "学生", "school": "SYN大学", "expected_graduation": "2028-03",
              "kango_soto": True, "seikeihi_futan": True}


class HouseholdScenarioTest(unittest.TestCase):
    """The city's real sequence for one household (I03: 19歳 兄姉等 c1, 16歳 c2, 7歳 c3), via dispatch only."""

    def test_household_through_the_window(self):
        call = Window(self)
        env = envelope("I03.json")
        receipt = env["shinsei"]["受付番号"]
        household = env["application"]["household"]

        # 1.1 online intake: the counted 19-year-old needs the 確認書, so the claim is held with the notices printed.
        got = call("intake", envelope=env)
        self.assertEqual(got["受付番号"], receipt)
        self.assertEqual(got["response"]["missing"], ["kakuninsho"])
        self.assertEqual(got["response"]["shinsei_status"], "要再申請")
        self.assertEqual(len(got["notices"]), 2)
        self.assertIn("監護相当・生計費の負担についての確認書", got["notices"][0])
        self.assertEqual(call("status_list"), [{"受付番号": receipt, "請求年月日": "2024-10-15", "status": "認定保留"}])
        self.assertEqual(call("hold_list"), [{"受付番号": receipt, "返戻保留日": "2024-10-15",
                                              "不備書類種別": ["kakuninsho"]}])
        # 事由発生日 5 days before the claim: within 15 days, payment from the month after the event.
        dates = call("set_dates", receipt_no=receipt, event_date="2024-10-10", submitted_date="2024-10-15",
                     registered_on="2024-10-15")
        self.assertTrue(dates["15日特例"]["applies"])
        self.assertEqual(dates["15日特例"]["payment_start"], "2024-11")

        # 返戻・保留: the first 不足書類 letter falls due one month after the hold (city setting [1, 2]).
        self.assertEqual(call("letters_due", on="2024-11-15", schedule_months=[1, 2]),
                         [{"受付番号": receipt, "回": 1, "申請書類提出期限日": "2024-11-15"}])
        letter = call("render_shortage_letter", receipt_no=receipt, on="2024-11-15")
        self.assertIn("（第1回）", letter)

        # 第三子 確認書 for c1, then the missing document arrives: the hold is released, the claim is 審査中.
        record = call("kakuninsho_register", household=household, child_id="c1", as_of="2024-11-20", fields=KAKUNINSHO)
        self.assertTrue(record["supported"])
        complete = dict(env["application"], submitted=["ninteiseikyusho", "kakuninsho"])
        self.assertEqual(call("check_application", application=complete, as_of="2024-10-15", receipt_no=receipt,
                              submitted_on="2024-11-20")["status"], "accept")
        self.assertEqual(call("hold_list"), [])
        self.assertEqual(call("hold_summary", receipt_no=receipt, on="2024-12-01"),
                         {"受付番号": receipt, "保留日数": 36, "通知回数": 1, "督促回数": 0, "解除": True})
        self.assertEqual(call("status_list")[0]["status"], "審査中")

        # 1.2 review + decision: 認定 with an automatic 認定番号; intake records it; the claim becomes a 受給者.
        case = {"請求者番号": env["shinsei"]["宛名番号"], "請求年月日": "2024-10-15", "請求事由": "転入",
                "認定開始月": "2024-11", "application": complete, "口座": {"登録": True, "名義一致": True}}
        decided = call("decide", receipt_no=receipt, result="認定", on="2024-11-25", case=case, opened_on="2024-11-20",
                       現況届="要")
        self.assertEqual((decided["審査状況"], decided["認定番号"], decided["支給開始年月"]),
                         ("認定済", "0000001", "2024-11"))
        self.assertEqual(call("status_list")[0]["status"], "認定済み")
        self.assertEqual([h["操作"] for h in call("review_history", receipt_no=receipt)], ["審査登録", "審査結果登録"])

        # 5.2 現況届 receipt (online) and 5.3 review of the submitted 現況届 for that 受給者.
        row = {"受付番号": "SYN202506100001", "受付日": "2025-06-10", "application": complete}
        self.assertEqual(call("status_import_online", envelope=row)["state"], "imported")
        reviewed = call("review_submitted", as_of="2025-06-30",
                        submissions={receipt: {"提出日": "2025-06-10", "children": [{"id": "c1", "supported": True}]}})
        self.assertEqual(reviewed["未提出"], [])
        # c2 (16) is 第2子 10,000 and c3 (8) 第3子 30,000; c1 (20) is counted only.
        self.assertEqual(reviewed["reviewed"][0]["変更後"], {"支給対象児童数": 2, "所得要件": "適合", "月額": 40000})
        self.assertEqual([c["受給者番号"] for c in call("change_list")], [receipt])

        # 6.2 payment amount: December 2024 pays October and November, 40,000 each.
        self.assertEqual(call("payment_amount", household=household, pay_month="2024-12")["total"], 80000)

        # 2.5 the 22-year batch. c2 passed the 児童 cap on 2027-03-31 and gets its own 確認書; c1 (born 2005-06-10)
        # leaves the count after 2028-03-31, so c3 drops from 第3子 (30,000) to 第2子 (10,000).
        call("kakuninsho_register", household=household, child_id="c2", as_of="2027-04-15", fields=KAKUNINSHO)
        later = dict(household, children=[dict(c, supported=True) if c["id"] == "c2" else c
                                          for c in household["children"]])
        revised = call("batch_revise_at_sibling_cap", households=[later], month="2028-04-01")
        self.assertEqual(len(revised), 1)
        self.assertEqual((revised[0]["children"], revised[0]["delta"]), (["c1"], -20000))

        # A second claim (I01, complete at intake) is withdrawn; a withdrawn claim cannot be decided.
        second = envelope("I01.json")
        other = call("intake", envelope=second)["受付番号"]
        self.assertEqual(call("withdraw", receipt_no=other, on="2024-10-20", reason="転出"),
                         {"申請取下げ登録日": "2024-10-20", "申請取下げ事由": "転出"})
        refused = call.raw("decide", receipt_no=other, result="却下", on="2024-10-21", reason="x",
                           case=dict(case, application=second["application"]))
        self.assertFalse(refused["ok"])
        self.assertIn("取下げ", refused["error"])
        self.assertEqual({r["受付番号"]: r["status"] for r in call("status_list")},
                         {receipt: "認定済み", other: "取下げ"})


def _household(hid, *births, **extra):
    return dict({"id": hid, "children": [{"id": "c%d" % i, "birth_date": b} for i, b in enumerate(births, 1)],
                 "income": {str(y): 3000000 for y in range(2020, 2027)}, "dependents": len(births),
                 "elderly_dependents": 0, "claimant": {"employee": False, "jan1_resident_here": {}}}, **extra)


class EveryOperationTest(unittest.TestCase):
    """Each op in OPERATIONS once through dispatch with minimal valid args (later rows use earlier rows' state)."""

    def test_every_operation_answers_ok(self):
        call = Window(self)
        h = _household("H1", "2020-04-01")
        sib = _household("H3", "2005-06-10", "2008-06-10", "2017-05-10")
        app_ok = {"household": h, "submitted": ["ninteiseikyusho"]}
        hold = {"受付番号": "R1", "返戻保留日": "2024-10-15", "返戻保留事由": "書類不備", "督促年月日": [], "解除日": None,
                "不備書類種別": [{"type": "kakuninsho", "label": "確認書", "提出状況": "未提出", "提出日": None}]}
        case = {"請求者番号": "SYN000000000009", "請求年月日": "2024-10-15", "請求事由": "出生", "認定開始月": "2024-11",
                "application": app_ok, "口座": {"登録": True, "名義一致": True}}
        status_row = {"受付番号": "SYN202506100001", "受付日": "2025-06-10", "application": app_ok}
        held = envelope("I02.json")["shinsei"]["受付番号"]
        table = [
            ("intake", {"envelope": envelope("I02.json")}),
            ("import_online_application", {"envelope": envelope("I01.json")}),
            ("register_claim", {"receipt_no": "R1", "claim": {"請求年月日": "2024-10-15", "household": h}}),
            ("set_dates", {"receipt_no": "R1", "event_date": "2024-10-01", "submitted_date": "2024-10-15",
                           "registered_on": "2024-10-15"}),
            ("judge_15day_rule", {"event_date": "2024-10-01", "submitted_date": "2024-10-10"}),
            ("monthly_amount", {"household": h, "as_of": "2024-11-01"}),
            ("check_application", {"application": app_ok, "as_of": "2024-10-15"}),
            ("notice_check", {"application": app_ok, "as_of": "2024-10-15"}),
            ("render_hold_notice", {"hold": hold}),
            ("render_hold_info", {"hold": hold}),
            ("hold_list", {}),
            ("render_shortage_letter", {"receipt_no": held, "on": "2024-11-15"}),
            ("letters_due", {"on": "2024-11-15", "schedule_months": [1]}),
            ("hold_summary", {"receipt_no": held, "on": "2024-11-15"}),
            ("withdraw", {"receipt_no": "R1", "on": "2024-10-20", "reason": "転出"}),
            ("claimant_list", {}),
            ("status_list", {}),
            ("set_category", {"receipt_no": "R1", "code": "5", "on": "2024-10-15"}),
            ("render_claim_form", {"receipt_no": "R1", "on": "2024-10-15",
                                   "juki_record": {"氏名": "SYN 太郎", "生年月日": "1990-01-01", "住所": "SYN市"}}),
            ("fetch_tenshutsu", {"juki": {"転出証明書情報": {"K1": {"番号": "1", "異動予定年月日": "2024-11-01"}}},
                                 "key": "K1", "on": "2024-10-15"}),
            ("search_moves", {"種別": "転出証明書情報"}),
            ("review_documents", {"application": app_ok, "as_of": "2024-10-15"}),
            ("examine", {"case": case}),
            ("income_status_warning", {"case": case}),
            ("decide", {"receipt_no": "R9", "result": "認定", "on": "2024-11-01", "現況届": "不要", "case": case}),
            ("decision_notice", {"receipt_no": "R9", "issued_on": "2024-11-02"}),
            ("assign_number", {}),
            ("assign_manual_number", {"number": "1234567"}),
            ("tax_missing", {}),
            ("review_history", {"receipt_no": "R9"}),
            ("revision_explain", {"household": h, "as_of": "2024-11-01"}),
            ("batch_revise", {"households": [h], "month": "2024-10"}),
            ("required_documents", {"household": sib, "as_of": "2024-10-15"}),
            ("kakuninsho_register", {"household": sib, "child_id": "c1", "as_of": "2024-10-15", "fields": KAKUNINSHO}),
            ("breakdown_at_sibling_cap", {"household": sib, "as_of": "2024-11-01"}),
            ("batch_revise_at_sibling_cap", {"households": [sib], "month": "2028-04-01"}),
            ("breakdown_at_child_cap", {"household": sib, "as_of": "2024-11-01"}),
            ("batch_revise_at_child_cap", {"households": [sib], "month": "2027-04-01"}),
            ("status_register", {"receipt_no": "SYN202506100002", "received_on": "2025-06-10", "application": app_ok}),
            ("status_amend", {"receipt_no": "SYN202506100002", "changes": {"受付日": "2025-06-11"}}),
            ("status_import_online", {"envelope": status_row, "filing_required": False}),
            ("status_decide_import", {"receipt_no": "SYN202506100001", "reflect": True}),
            ("status_check_punch", {"rows": [dict(status_row, 受付番号="SYN202506100003")]}),
            ("status_import_punch", {"rows": [dict(status_row, 受付番号="SYN202506100003")]}),
            ("status_export_errors", {"rows": []}),
            ("review_month", {"household": h, "as_of": "2025-06-01"}),
            ("auto_review", {"as_of": "2025-06-30"}),
            ("review_submitted", {"as_of": "2025-06-30", "submissions": {}}),
            ("change_list", {}),
            ("spouse_higher_income_list", {"as_of": "2025-06-30"}),
            ("extinguish_over_limit", {"as_of": "2025-06-30"}),
            ("payment_explain", {"household": h, "as_of": "2024-11-01"}),
            ("payment_amount", {"household": h, "pay_month": "2024-12"}),
        ]
        for op, args in table:
            with self.subTest(op=op):
                call(op, **args)
        # The remaining operations need registered filings, payment batches and receipt-capable destinations.
        from .test_workflow_operations import WorkflowTest
        exercised = {op for op, _ in table}
        for name in unittest.defaultTestLoader.getTestCaseNames(WorkflowTest):
            scenario = WorkflowTest(name)
            scenario.debug()
            exercised.update(scenario.exercised)
        self.assertEqual(exercised, set(app.OPERATIONS))


class WhitelistTest(unittest.TestCase):
    """OPERATIONS is exactly the adopted mapped functions; nothing else is reachable through the window."""

    def adopted_refs(self):
        mapping = json.loads((SUT / "mapping.json").read_text(encoding="utf-8"))
        refs = set()
        for fid, entry in mapping.items():
            if fid != "schema_version" and entry["kind"] != "not_adopted":
                refs |= {entry["ref"], entry.get("entrypoint", entry["ref"])}
        return refs

    def test_operations_are_exactly_the_adopted_mapped_functions(self):
        self.assertEqual(set(app.OPERATIONS.values()), self.adopted_refs())

    def test_unknown_operation_is_refused(self):
        m = app.Madoguchi()
        for op in ("nope", "register_hold", "open_review", "add_recipient", "process_envelope", "__init__", "_bind",
                   "dispatch", "core.explain_month", "jidou_kit/intake.py:IntakeLedger.withdraw"):
            with self.subTest(op=op):
                self.assertEqual(m.dispatch({"op": op, "args": {}}), {"ok": False, "error": "unknown_operation"})

    def test_forbidden_id_has_no_function(self):
        # 0270063 (passing 公金受取口座 data to other systems) is forbidden: no mapping entry, no op, no code.
        mapping = json.loads((SUT / "mapping.json").read_text(encoding="utf-8"))
        self.assertNotIn("0270063", mapping)
        for path in sorted((SUT / "jidou_kit").glob("*.py")):
            self.assertNotIn("0270063", path.read_text(encoding="utf-8"), path.name)
        m = app.Madoguchi()
        for op in ("0270063", "pass_public_funds_account", "export_account", "account_transfer"):
            self.assertEqual(m.dispatch({"op": op, "args": {}}), {"ok": False, "error": "unknown_operation"})

    def test_domain_and_shape_errors_are_answers_not_crashes(self):
        m = app.Madoguchi()
        self.assertFalse(m.dispatch({"op": "withdraw", "args": {"receipt_no": "X", "on": "2024-10-01",
                                                                 "reason": "x"}})["ok"])
        self.assertEqual(m.dispatch({"op": "withdraw", "args": {"receipt_no": "X", "on": "2024-10-01",
                                                                 "reason": "x"}})["error"], "not_found: X")
        self.assertTrue(m.dispatch({"op": "judge_15day_rule", "args": {"x": 1}})["error"].startswith("invalid_arguments"))
        self.assertFalse(m.dispatch({"op": "intake", "args": {"envelope": {"shinsei": {}}}})["ok"])
        self.assertFalse(m.dispatch({"op": "status_list", "args": []})["ok"])
        self.assertTrue(m.dispatch({"op": "monthly_amount", "args": {"household": [], "as_of": "2024-11-01"}})
                        ["error"].startswith("invalid_arguments"))
        self.assertFalse(m.dispatch("status_list")["ok"])
        refused = m.dispatch({"op": "decide", "args": {"receipt_no": "R", "result": "認定", "on": "2024-11-01",
                                                       "case": {"請求者番号": "S"}}})
        self.assertFalse(refused["ok"])
        self.assertTrue(refused["findings"]["errors"])


if __name__ == "__main__":
    unittest.main()
