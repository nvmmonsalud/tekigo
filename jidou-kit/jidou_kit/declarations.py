"""Annual filing requests, overdue reminders and recorded non-filing decisions."""
from datetime import date
from . import core, status_review
from .exchange import day


class Declarations:
    def __init__(self, register, status, settlement, mail):
        self.register = register
        self.status = status
        self.settlement = settlement
        self.mail = mail
        self.requests = {}
        self.actions = {}

    # 機能ID: 0270428
    # 機能ID: 0270429
    def request(self, rid, year, due, deliver=False):
        rec = self.register.get(rid)
        deadline = core.to_date(due)
        if type(year) is not int or deadline.year != year or rec["現況届"] != "要" or rec["status"] != status_review.STATUS_ACTIVE:
            raise ValueError("invalid declaration year, deadline or recipient")
        key = (rid, year)
        existing = self.requests.get(key)
        if existing and existing["due"] != due:
            raise ValueError("a different deadline was already registered")
        row = {"recipient": rid, "year": year, "due": deadline.isoformat(), "form": "児童手当　現況届",
               "items": ["受給者番号", "児童の監護状況", "生計関係", "提出年月日"]}
        self.requests.setdefault(key, row)
        return self.mail.document("declaration_request", f"{rid}/{year}", "recipient/" + rid,
                                  "児童手当現況届の提出について", row, deliver)

    # 機能ID: 0270273
    def mark_received(self, rid, year, receipt):
        row = self.requests[rid, year]
        filing = self.status.get(receipt)
        if filing["application"]["household"]["id"] != self.register.get(rid)["household"]["id"]:
            raise ValueError("declaration belongs to another household")
        if core.to_date(filing["受付日"]).year < year:
            raise ValueError("filing predates declaration year")
        for key, other in self.requests.items():
            if key != (rid, year) and other.get("receipt") == receipt:
                raise ValueError("declaration receipt already matched")
        row["receipt"] = receipt
        return dict(row)

    # 機能ID: 0270442
    # 機能ID: 0270443
    def review_notice(self, rid, form="general", deliver=False):
        rec = self.register.get(rid)
        if form not in ("general", "facility"):
            raise ValueError("expected general or facility notice form")
        if rec["status"] == status_review.STATUS_EXTINGUISHED and rec.get("消滅事由") == "所得上限限度額超過":
            kind, title = "annual_ended", "児童手当支給事由消滅通知書"
            fields = {"recipient": rid, "on": rec["消滅日"], "reason": rec["消滅事由"]}
        elif rec["status"] == status_review.STATUS_ACTIVE and rec.get("直近審査変更項目") == []:
            kind, title = "annual_continued", "児童手当　継続認定通知書　兼　支払通知書"
            fields = {"recipient": rid, "on": rec["審査日"], "amount": rec["月額"]}
        else:
            raise ValueError("no unchanged annual review or income-based termination")
        if form == "facility":
            title += "（施設等受給者用）"
        return self.mail.document(kind, rid, "recipient/" + rid, title, fields, deliver)

    def _overdue(self, rid, year, on):
        row = self.requests[rid, year]
        if row.get("receipt") or day(on) <= row["due"]:
            raise ValueError("declaration is not outstanding past its deadline")
        return row

    # 機能ID: 0270436
    def reminder(self, rid, year, on, deliver=False):
        row = self._overdue(rid, year, on)
        return self.mail.document("declaration_reminder", f"{rid}/{year}", "recipient/" + rid,
                                  "児童手当 現況届の提出について（督促）", dict(row, issued=day(on)), deliver)

    # 機能ID: 0270437
    def suspend(self, rid, year, on):
        self._overdue(rid, year, on)
        hold = self.settlement.hold_payment(rid, on, "現況届未提出")
        self.actions[rid, year, "suspension"] = dict(hold, year=year)
        return dict(self.actions[rid, year, "suspension"])

    # 機能ID: 0270292
    def expire(self, rid, year, on):
        first = self._overdue(rid, year, on)
        self._overdue(rid, year + 1, on)
        due = core.to_date(first["due"])
        anniversary = date(year + 2, due.month, min(due.day, 28) if due.month == 2 else due.day)
        held = self.settlement.holds.get(rid, [])
        rec = self.register.recipients[rid]
        if (core.to_date(on) < anniversary or (rid, year, "suspension") not in self.actions
                or not held or not held[-1]["held"] or held[-1]["reason"] != "現況届未提出"
                or rec["status"] != status_review.STATUS_ACTIVE):
            raise ValueError("expiry needs a current non-filing suspension and two elapsed years")
        row = {"recipient": rid, "year": year, "reason": "現況届未提出による時効", "on": day(on)}
        rec.update(status=status_review.STATUS_EXTINGUISHED, 消滅日=row["on"], 消滅事由=row["reason"])
        self.actions[rid, year, "expiry"] = row
        return dict(row)

    # 機能ID: 0270439
    # 機能ID: 0270441
    def decision_notice(self, rid, year, decision, deliver=False):
        row = self.actions[rid, year, decision]
        title = {"expiry": "児童手当支給事由消滅通知書", "suspension": "児童手当　支払差止通知書"}[decision]
        return self.mail.document("nonfiling_" + decision, f"{rid}/{year}", "recipient/" + rid, title, row, deliver)
