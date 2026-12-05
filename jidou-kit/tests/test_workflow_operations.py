"""Business-result tests through the JSON window and independently opened destination inboxes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from jidou_kit.app import Madoguchi
from jidou_kit.exchange import Mailbox


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "received.sqlite"
        self.addresses = ["recipient/R1", "recipient/Child", "agency/payments", "agency/finance", "agency/reporting", "agency/print"]
        self.window = Madoguchi(mailboxes={s: Mailbox(s, self.db) for s in self.addresses}, postal_receipts=self.db.parent)
        self.exercised = set()
        self.house = {"id": "H1", "children": [{"id": "C1", "birth_date": "2017-05-10"}], "income": {},
                      "claimant": {"employee": False, "jan1_resident_here": {}}}
        self.enroll("R1", self.house)

    def enroll(self, rid, house):
        case = {"請求者番号": rid, "請求年月日": "2024-10-15", "請求事由": "出生", "認定開始月": "2024-11",
                "application": {"household": house, "submitted": ["ninteiseikyusho"]},
                "口座": {"登録": True, "名義一致": True}}
        self.call("decide", receipt_no=rid, result="認定", on="2024-10-16", case=case, 現況届="要")

    def call(self, op, **args):
        response = self.window.dispatch(json.loads(json.dumps({"op": op, "args": args})))
        self.assertTrue(response["ok"], (op, response))
        self.exercised.add(op)
        return response["result"]

    def refused(self, op, **args):
        self.assertFalse(self.window.dispatch({"op": op, "args": args})["ok"], op)

    def received(self, packet, destination, kind):
        self.assertEqual(packet["kind"], kind)
        self.assertEqual(packet["receipt"]["destination"], destination)
        stored = Mailbox(destination, self.db).read(packet["receipt"]["digest"])
        self.assertEqual(stored, {k: v for k, v in packet.items() if k != "receipt"})
        return stored["fields"]

    # 機能ID: 0270024
    def test_certification_export(self):
        data = self.call("certification_export", receipt_no="R1")
        self.assertEqual((data["請求者番号"], data["認定番号"], data["支給開始年月"]), ("R1", "0000001", "2024-11"))
        self.call("decide", receipt_no="R2", result="却下", reason="missing form", on="2024-10-17",
                  case={"請求者番号": "P2"})
        self.refused("certification_export", receipt_no="R2")

    # 機能ID: 0270442
    def test_continued_review_notice(self):
        self.refused("annual_review_notice", rid="R1")
        args = {"submissions": {"R1": {"提出日": "2025-06-10"}}, "as_of": "2025-06-30"}
        self.call("review_submitted", **args)
        self.refused("annual_review_notice", rid="R1")
        self.call("review_submitted", **dict(args, as_of="2026-06-30",
                                             submissions={"R1": {"提出日": "2026-06-10"}}))
        notice = self.call("annual_review_notice", rid="R1", form="facility", deliver=True)
        self.assertIn("施設等受給者用", notice["title"])
        self.assertEqual(self.received(notice, "recipient/R1", "annual_continued"),
                         {"recipient": "R1", "on": "2026-06-30", "amount": 10000})

    # 機能ID: 0270443
    def test_ended_review_notice(self):
        house = dict(self.house, id="HH", children=[{"id": "HC", "birth_date": "2017-05-10"}],
                     income={"2022": 1000000, "2023": 20000000},
                     claimant={"employee": False, "jan1_resident_here": {"2022": True, "2023": True}})
        self.call("decide", receipt_no="H", case={"請求者番号": "H", "請求年月日": "2024-03-15",
                  "認定開始月": "2024-04", "請求事由": "出生", "口座": {"登録": True, "名義一致": True},
                  "application": {"household": house, "submitted": ["ninteiseikyusho"]}},
                  result="認定", on="2024-03-16", 現況届="要")
        self.call("extinguish_over_limit", ids=["H"], as_of="2024-09-01")
        self.refused("annual_review_notice", rid="H", deliver=True)
        self.window.mail.mailboxes["recipient/H"] = Mailbox("recipient/H", self.db)
        packet = self.call("annual_review_notice", rid="H", deliver=True)
        self.assertEqual(self.received(packet, "recipient/H", "annual_ended")["reason"], "所得上限限度額超過")

    def test_claim_hold_delivery(self):
        env = json.loads((Path(__file__).parent / "applications/I03.json").read_text())["request"]
        receipt = self.call("intake", envelope=env)["受付番号"]
        recipient = "recipient/" + env["shinsei"]["宛名番号"]
        self.refused("render_hold_notice", receipt_no=receipt, deliver=True)
        self.window.mail.mailboxes[recipient] = Mailbox(recipient, self.db)
        packet = self.call("render_hold_notice", receipt_no=receipt, deliver=True)
        self.assertEqual(self.received(packet, recipient, "intake_hold")["missing"], ["kakuninsho"])
        self.call("check_application", receipt_no=receipt, as_of="2024-10-15",
                  application=dict(env["application"], submitted=["ninteiseikyusho", "kakuninsho"]))
        self.refused("render_hold_notice", receipt_no=receipt, deliver=True)

    def filing(self, kind, receipt, channel, docs, **details):
        row = self.call(kind + "_filing", receipt=receipt, rid="R1", on="2024-11-01", channel=channel,
                        source_reference=channel + "/" + receipt, submitted=docs, **details)
        self.assertEqual((row["receipt"], row["source_reference"], row["channel"], row["rid"]),
                         (receipt, channel + "/" + receipt, channel, "R1"))
        self.assertEqual(row["details"], details.get("changes", details.get("household", details)))
        return row

    # 機能ID: 0270231
    # 機能ID: 0270234
    # 機能ID: 0270235
    # 機能ID: 0270237
    # 機能ID: 0270409
    def test_revision(self):
        new = copy.deepcopy(self.house)
        new["children"].append({"id": "C2", "birth_date": "2020-05-01"})
        held = self.filing("revision", "A1", "paper", [], household=new)
        self.assertEqual(held["documents"]["missing"], ["revision_request"])
        self.refused("review_revision", receipt="A1", on="2024-11-02", approve=True, reason="increase")
        rejected = self.call("review_revision", receipt="A1", on="2024-11-02", approve=False, reason="missing form")
        self.assertEqual((rejected["result"], rejected["reason"]), ("rejected", "missing form"))
        packet = self.call("revision_notice", receipt="A1", deliver=True)
        self.assertEqual(self.received(packet, "recipient/R1", "revision_rejected")["reason"], "missing form")
        row = self.filing("revision", "A2", "online", ["revision_request"], household=new)
        self.assertTrue(row["documents"]["complete"])
        revised = self.call("review_revision", receipt="A2", on="2024-11-03", approve=True, reason="child added")
        self.assertEqual((revised["before"], revised["proposed"]), (10000, 20000))
        self.assertEqual(self.window.status_review.get("R1")["月額"], 20000)
        self.refused("review_revision", receipt="A2", on="2024-11-04", approve=False, reason="duplicate")
        packet = self.call("revision_notice", receipt="A2", deliver=True)
        self.assertEqual(self.received(packet, "recipient/R1", "revision_approved")["proposed"], 20000)

    def end_entitlement(self):
        row = self.filing("termination", "T1", "online", ["termination_filing"], cause="転出", effective="2024-11-10")
        self.assertTrue(row["documents"]["complete"])
        self.refused("terminate", receipt="T1", on="2024-11-09")
        ended = self.call("terminate", receipt="T1", on="2024-11-10")
        self.assertEqual(ended["cause"], "転出")
        self.assertEqual(self.window.status_review.get("R1")["status"], "消滅")

    # 機能ID: 0270220
    # 機能ID: 0270241
    # 機能ID: 0270242
    # 機能ID: 0270244
    # 機能ID: 0270245
    # 機能ID: 0270246
    # 機能ID: 0270419
    def test_termination(self):
        self.assertEqual(self.call("removed_from_register", removals={"R1": "2024-12-01", "C1": "2024-10-01",
                                                                       "Other": "2024-10-01"}, on="2024-11-01"),
                         [{"recipient": "R1", "removed": "C1"}])
        self.assertEqual(self.call("termination_age", since="2035-04-01", on="2036-04-01"),
                         [{"recipient": "R1", "child": "C1"}])
        paper = self.filing("termination", "T0", "paper", [], cause="転出", effective="2024-11-01")
        self.assertEqual(paper["documents"]["missing"], ["termination_filing"])
        self.refused("terminate", receipt="T0", on="2024-11-01")
        self.end_entitlement()
        packet = self.call("termination_notice", receipt="T1", deliver=True)
        self.assertEqual(self.received(packet, "recipient/R1", "termination_terminated")["effective"], "2024-11-10")
        exported = self.call("termination_export", receipt="T1")
        self.assertEqual(exported, {"受付番号": "T1", "受給者番号": "R1", "資格": "消滅", "消滅日": "2024-11-10", "事由": "転出"})

    # 機能ID: 0270254
    # 機能ID: 0270256
    # 機能ID: 0270422
    def test_unpaid(self):
        self.end_entitlement()
        for claim, award, outcome in [("U1", 0, "rejected"), ("U2", 10000, "approved")]:
            filed = self.call("unpaid_filing", claim=claim, termination="T1", claimant="Child", amount=10000, period="2024-11")
            self.assertEqual((filed["period"], filed["claimed"], filed["recipient"]), ("2024-11", 10000, "R1"))
            self.refused("unpaid_decision", claim=claim, award=10001, reason="excess", on="2024-11-12")
            reason = "verified" if award else "insufficient evidence"
            decided = self.call("unpaid_decision", claim=claim, award=award, reason=reason, on="2024-11-12")
            self.assertEqual((decided["result"], decided["award"]), (outcome, award))
            self.refused("unpaid_handoff", claim=claim)
            notice = self.call("unpaid_notice", claim=claim, deliver=True)
            fields = self.received(notice, "recipient/Child", "unpaid_" + outcome)
            self.assertEqual((fields["award"], fields["reason"]), (award, reason))
        self.refused("unpaid_handoff", claim="U1")
        packet = self.call("unpaid_handoff", claim="U2")
        self.assertEqual(self.received(packet, "agency/payments", "unpaid_payout"),
                         {"payee": "Child", "amount": 10000, "period": "2024-11"})
        self.assertEqual(self.call("unpaid_handoff", claim="U2")["receipt"], packet["receipt"])

    # 機能ID: 0270261
    # 機能ID: 0270262
    # 機能ID: 0270263
    # 機能ID: 0270423
    def test_change(self):
        registry = {"R1": {"district": "D2"}, "Unknown": {"district": "D1"}}
        selected = self.call("change_candidates", registry=registry)
        self.assertEqual(selected, [{"recipient": "R1", "changes": {"district": {"before": None, "after": "D2"}}}])
        reviewed = self.call("administrative_change", rid="R1", registry_values=registry["R1"],
                             source_reference="register-1", on="2024-11-01", apply=True)
        self.assertEqual(reviewed["changes"], selected[0]["changes"])
        self.assertEqual(self.call("change_candidates", registry=registry), [])
        pending = self.filing("change", "C1", "paper", [], changes={"account_ref": "B"})
        self.assertEqual(pending["documents"]["missing"], ["change_filing"])
        self.refused("post_change", receipt="C1", on="2024-11-02", registry_values={"account_ref": "B"})
        self.filing("change", "C2", "online", ["change_filing"], changes={"account_ref": "B"})
        self.refused("post_change", receipt="C2", on="2024-11-02", registry_values={"account_ref": "X"})
        updated = self.call("post_change", receipt="C2", on="2024-11-02", registry_values={"account_ref": "B"})
        self.assertTrue(updated["verified"])
        self.assertEqual(self.window.status_review.get("R1")["account_ref"], "B")

    def select(self):
        self.call("administrative_change", rid="R1", registry_values={"account_ref": "First"},
                  source_reference="bank-1", on="2024-11-01", apply=True)
        batch = self.call("select_payees", month="2024-12")
        self.assertEqual(set(batch), {"R1"})
        self.assertEqual(batch["R1"]["months"], [{"month": "2024-11", "amount": 10000}])
        self.assertEqual(batch["R1"]["gross"], 10000)

    def adjustments(self):
        for op, category, amount, net in [("collect", "collection", 1100, 8900), ("donate", "donation", 900, 8000)]:
            args = dict(month="2024-12", rid="R1", purpose="school", authority=op + "-mandate")
            self.refused(op, amount=11000, **args)
            row = self.call(op, amount=amount, **args)
            self.assertEqual(row["net"], net)
            self.assertEqual(row["adjustments"][category]["authority"], args["authority"])
            self.refused(op, amount=amount, **args)
            packet = self.call("deduction_notice", month="2024-12", rid="R1", category=category, deliver=True)
            self.assertEqual(self.received(packet, "recipient/R1", category)["amount"], amount)

    # 機能ID: 0270298
    # 機能ID: 0270310
    # 機能ID: 0270317
    # 機能ID: 0270324
    # 機能ID: 0270448
    # 機能ID: 0270449
    def test_payment(self):
        self.select()
        self.adjustments()
        output = self.call("disbursement", month="2024-12", deliver=True)
        self.assertEqual(self.received(output, "agency/finance", "disbursement"),
                         {"month": "2024-12", "total": 8000, "lines": [{"recipient": "R1", "account": "First", "amount": 8000}]})
        self.assertEqual(self.call("disbursement", month="2024-12", deliver=True), output)

    # 機能ID: 0270313
    # 機能ID: 0270314
    def test_retry(self):
        self.select()
        self.call("disbursement", month="2024-12", deliver=True)
        failed = {"recipient": "R1", "account": "First", "amount": 10000, "reason": "closed"}
        args = {"month": "2024-12", "bank_reference": "Return-1"}
        self.refused("receive_failures", rows=[failed, dict(failed, recipient="Unknown")], **args)
        self.refused("receive_failures", rows=[dict(failed, amount=1)], **args)
        received = self.call("receive_failures", rows=[failed], **args)
        self.assertEqual(received["R1"], dict(failed, bank_reference="Return-1"))
        self.refused("retry_transfer", month="2024-12", rid="R1")
        fixed = self.call("correct_account", month="2024-12", rid="R1", account="Second")
        self.assertEqual(fixed["corrected_account"], "Second")
        packet = self.call("retry_transfer", month="2024-12", rid="R1", deliver=True)
        self.assertEqual(self.received(packet, "agency/finance", "retry"),
                         {"month": "2024-12", "recipient": "R1", "amount": 10000, "account": "Second", "bank_reference": "Return-1"})
        self.refused("correct_account", month="2024-12", rid="R1", account="Third")

    # 機能ID: 0270329
    def test_report(self):
        self.select()
        self.adjustments()
        plain = self.call("payment_report", month="2024-12")
        self.assertEqual(plain["fields"], {"month": "2024-12", "recipients": 1, "gross": 10000, "net": 8000})
        packet = self.call("payment_report", month="2024-12", group_by="deduction", deliver=True)
        fields = self.received(packet, "agency/reporting", "payment_report")
        self.assertEqual(fields["subtotals"], {"collection": 1100, "donation": 900})
        self.assertEqual(fields["net"] + sum(fields["subtotals"].values()), fields["gross"])

    # 機能ID: 0270326
    # 機能ID: 0270327
    # 機能ID: 0270451
    def test_hold(self):
        for release, date in [(False, "2024-11-01"), (True, "2024-12-02")]:
            row = self.call("hold_payment", rid="R1", on=date, reason="account check", release=release)
            self.assertEqual(row["held"], not release)
            self.refused("hold_payment", rid="R1", on=date, reason="duplicate", release=release)
            packet = self.call("hold_notice", rid="R1", deliver=True)
            self.assertEqual(self.received(packet, "recipient/R1", "payment_hold"), row)
            if not release:
                self.assertEqual(self.call("select_payees", month="2024-12"), {})
        self.assertIn("R1", self.call("select_payees", month="2025-02"))

    def request(self, year):
        packet = self.call("declaration_request", rid="R1", year=year, due=f"{year}-06-30", deliver=True)
        row = self.received(packet, "recipient/R1", "declaration_request")
        self.assertEqual((row["year"], row["form"], row["due"]), (year, "児童手当　現況届", f"{year}-06-30"))
        self.assertIn("児童の監護状況", row["items"])

    # 機能ID: 0270292
    # 機能ID: 0270428
    # 機能ID: 0270429
    # 機能ID: 0270436
    # 機能ID: 0270437
    # 機能ID: 0270439
    # 機能ID: 0270441
    def test_declarations(self):
        self.request(2025)
        self.refused("declaration_reminder", rid="R1", year=2025, on="2025-06-30")
        reminder = self.call("declaration_reminder", rid="R1", year=2025, on="2025-07-01", deliver=True)
        self.assertEqual(self.received(reminder, "recipient/R1", "declaration_reminder")["issued"], "2025-07-01")
        held = self.call("declaration_suspend", rid="R1", year=2025, on="2025-08-01")
        self.assertTrue(held["held"])
        notice = self.call("declaration_decision_notice", rid="R1", year=2025, decision="suspension", deliver=True)
        self.assertEqual(self.received(notice, "recipient/R1", "nonfiling_suspension")["reason"], "現況届未提出")
        self.request(2026)
        self.refused("declaration_expire", rid="R1", year=2025, on="2027-06-29")
        expired = self.call("declaration_expire", rid="R1", year=2025, on="2027-06-30")
        self.assertEqual(expired["on"], "2027-06-30")
        self.assertEqual(self.window.status_review.get("R1")["status"], "消滅")
        notice = self.call("declaration_decision_notice", rid="R1", year=2025, decision="expiry", deliver=True)
        self.assertEqual(self.received(notice, "recipient/R1", "nonfiling_expiry")["reason"], "現況届未提出による時効")

    # 機能ID: 0270273
    def test_received(self):
        self.request(2025)
        receipt = "SYN202506100001"
        self.refused("status_register", receipt_no=receipt, received_on="2025-06-10",
                     declaration={"rid": "Other", "year": 2025},
                     application={"household": self.house, "submitted": ["status_form"]})
        row = self.call("status_register", receipt_no=receipt, received_on="2025-06-10",
                        declaration={"rid": "R1", "year": 2025},
                        application={"household": self.house, "submitted": ["status_form"]})
        self.assertEqual(row["受付番号"], receipt)
        self.request(2025)
        self.refused("declaration_suspend", rid="R1", year=2025, on="2025-08-01")

    def test_receiver_failure(self):
        self.select()
        mail = self.window.settlement.mail
        class WrongReceiver:
            def receive(self, packet):
                return {"destination": packet["destination"], "digest": "wrong"}
        mail.mailboxes["agency/finance"] = WrongReceiver()
        self.refused("disbursement", month="2024-12", deliver=True)
        del mail.mailboxes["agency/finance"]
        self.refused("disbursement", month="2024-12", deliver=True)
        self.assertNotIn("2024-12", self.window.settlement.submitted)

    def test_revised_award_starts_in_the_revision_month(self):
        new = copy.deepcopy(self.house)
        new["children"].append({"id": "C2", "birth_date": "2018-06-01"})
        self.filing("revision", "A3", "paper", ["revision_request"], household=new)
        self.call("review_revision", receipt="A3", on="2025-01-02", approve=True, reason="child added")
        batch = self.call("select_payees", month="2025-02")
        self.assertEqual(batch["R1"]["months"], [{"month": "2024-12", "amount": 10000},
                                                  {"month": "2025-01", "amount": 20000}])
        self.refused("disbursement", month="2025-02", deliver=True)
        self.call("administrative_change", rid="R1", registry_values={"account_ref": "First"},
                  source_reference="bank-1", on="2025-01-15", apply=True)
        packet = self.call("disbursement", month="2025-02", deliver=True)
        self.assertEqual(self.received(packet, "agency/finance", "disbursement")["total"], 30000)

    def test_postal_handoff_requires_recipient_delivery(self):
        self.call("decide", receipt_no="R2", result="却下", reason="書類不備", on="2024-10-17",
                  case={"請求者番号": "P2"})
        for rid, claimant, decision in [("R1", "R1", "認定"), ("R2", "P2", "却下")]:
            args = dict(receipt_no=rid, issued_on="2024-10-18", post=True)
            pending = self.call("decision_notice", **args)
            self.assertEqual((pending["status"], pending["decision"]), ("awaiting_delivery", decision))
            job = Mailbox("agency/print", self.db).read(pending["dispatch_id"])
            self.assertEqual(job["fields"]["addressee"], claimant)
            event_path = self.db.parent / (pending["dispatch_id"] + ".json")
            event = {"dispatch_id": pending["dispatch_id"], "addressee": claimant, "status": "in_transit"}
            event_path.write_text(json.dumps(event))
            self.assertEqual(self.call("decision_notice", **args), pending)
            event_path.write_text(json.dumps(dict(event, status="delivered", addressee="Other")))
            self.refused("decision_notice", **args)
