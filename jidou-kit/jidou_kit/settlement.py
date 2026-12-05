"""Payment selection, deductions, accounting exports and bank-return reconciliation."""
import copy

from . import core, payment, status_review
from .exchange import day, identifier, yen


class Settlement:
    def __init__(self, register, mail):
        self.register = register
        self.mail = mail
        self.batches = {}
        self.holds = {}
        self.submitted = set()
        self.exports = {}
        self.failures = {}

    # 機能ID: 0270326
    # 機能ID: 0270327
    def hold_payment(self, rid, on, reason, release=False):
        rec = self.register.recipients[rid]
        if rec["status"] != status_review.STATUS_ACTIVE or type(release) is not bool:
            raise ValueError("invalid payment hold")
        stamp = day(on)
        history = self.holds.get(rid, [])
        if history and stamp < history[-1]["on"]:
            raise ValueError("payment hold predates the last action")
        held = bool(history and history[-1]["held"])
        if release != held:
            raise ValueError("payment hold state conflicts with this action")
        row = {"recipient": rid, "on": stamp, "held": not release, "reason": identifier(reason)}
        self.holds.setdefault(rid, []).append(row)
        return dict(row)

    # 機能ID: 0270451
    def hold_notice(self, rid, deliver=False):
        row = self.holds[rid][-1]
        title = "児童手当　支払差止通知書" if row["held"] else "児童手当　支払差止解除通知書"
        return self.mail.document("payment_hold", rid, "recipient/" + rid, title, row, deliver)

    # 機能ID: 0270298
    def select_payees(self, month):
        """Freeze the eligible population and amounts for this regular payment batch."""
        if not isinstance(month, str) or len(month) != 7 or day(month + "-01")[:7] != month:
            raise ValueError("expected a YYYY-MM payment month")
        if month in self.batches:
            return copy.deepcopy(self.batches[month])
        periods = payment.payment_period(month)
        batch = {}
        for rid, rec in sorted(self.register.recipients.items()):
            holds = [entry for entry in self.holds.get(rid, []) if entry["on"][:7] <= month]
            if rec["status"] != status_review.STATUS_ACTIVE or (holds and holds[-1]["held"]):
                continue
            rows = []
            for period in periods:
                if period >= rec.get("支給開始年月", ""):
                    household = next((change["before"] for change in rec.get("award_changes", [])
                                      if change["on"][:7] > period), rec["household"])
                    rows.append({"month": period, "amount": payment.monthly_amount(household, period + "-01")})
            gross = sum(r["amount"] for r in rows)
            if gross:
                batch[rid] = {"recipient": rid, "account": rec.get("account_ref"), "months": rows,
                              "gross": gross, "net": gross, "adjustments": {}}
        self.batches[month] = batch
        return copy.deepcopy(batch)

    def _check_adjustment(self, month, rid, category, authority, amount, purpose):
        row = self.batches[month][rid]
        if month in self.exports or category in row["adjustments"]:
            raise ValueError("payment is frozen or this adjustment is already registered")
        if yen(amount) > row["net"]:
            raise ValueError("deduction exceeds available payment")
        return {"category": category, "authority": identifier(authority), "amount": amount,
                "purpose": identifier(purpose), "net_after": row["net"] - amount}

    def _post(self, month, rid, adjustment):
        row = self.batches[month][rid]
        row["net"] = adjustment["net_after"]
        row["adjustments"][adjustment["category"]] = adjustment
        return copy.deepcopy(row)

    # 機能ID: 0270317
    def collect(self, month, rid, authority, amount, purpose):
        return self._post(month, rid, self._check_adjustment(month, rid, "collection", authority, amount, purpose))

    # 機能ID: 0270324
    def donate(self, month, rid, authority, amount, purpose):
        return self._post(month, rid, self._check_adjustment(month, rid, "donation", authority, amount, purpose))

    # 機能ID: 0270448
    # 機能ID: 0270449
    def deduction_notice(self, month, rid, category, deliver=False):
        row = self.batches[month][rid]["adjustments"][category]
        title = {"collection": "児童手当に係る徴収通知書", "donation": "児童手当に係る寄附受領証明書"}[category]
        return self.mail.document(category, month + "/" + rid, "recipient/" + rid, title,
                                  dict(row, recipient=rid, payment_month=month), deliver)

    # 機能ID: 0270310
    def disbursement(self, month, deliver=False):
        if month not in self.exports:
            lines = []
            for rid, row in sorted(self.batches[month].items()):
                if row["net"] > 0:
                    account = identifier(self.register.recipients[rid].get("account_ref"))
                    lines.append({"recipient": rid, "account": account, "amount": row["net"]})
            if not lines:
                raise ValueError("empty disbursement")
            self.exports[month] = {"month": month, "lines": lines, "total": sum(r["amount"] for r in lines)}
        packet = self.mail.document("disbursement", month, "agency/finance", "支出情報", self.exports[month], deliver)
        if deliver:
            self.submitted.add(month)
        return packet

    # 機能ID: 0270313
    def receive_failures(self, month, bank_reference, rows):
        if month not in self.submitted or not isinstance(rows, list) or not rows:
            raise ValueError("a submitted batch and bank return rows are required")
        identifier(bank_reference)
        transfers = {line["recipient"]: line for line in self.exports[month]["lines"]}
        result = {}
        for row in rows:
            rid = row["recipient"]
            if rid in result or (month, rid) in self.failures or rid not in transfers:
                raise ValueError("unmatched or duplicate return")
            if yen(row["amount"]) != transfers[rid]["amount"] or row["account"] != transfers[rid]["account"]:
                raise ValueError("bank return does not match the submitted transfer")
            result[rid] = dict(transfers[rid], reason=identifier(row["reason"]), bank_reference=bank_reference)
        for rid, item in result.items():
            self.failures[month, rid] = item
        return copy.deepcopy(result)

    # 機能ID: 0270313
    def correct_account(self, month, rid, account):
        failure = self.failures[month, rid]
        if "retry_submitted" in failure or identifier(account) == failure["account"]:
            raise ValueError("a new account is required before resubmission")
        failure["corrected_account"] = account
        self.register.recipients[rid]["account_ref"] = account
        return copy.deepcopy(failure)

    # 機能ID: 0270314
    def retry_transfer(self, month, rid, deliver=False):
        row = self.failures[month, rid]
        if "corrected_account" not in row:
            raise ValueError("bank return needs an account correction")
        fields = {"month": month, "recipient": rid, "account": row["corrected_account"],
                  "amount": row["amount"], "bank_reference": row["bank_reference"]}
        packet = self.mail.document("retry", month + "/" + rid, "agency/finance", "再振込用支出情報", fields, deliver)
        if deliver:
            row["retry_submitted"] = packet["receipt"]["digest"]
        return packet

    # 機能ID: 0270329
    def payment_report(self, month, group_by=None, deliver=False):
        """Reconcile the frozen payee population and deductions; optionally subtotal by deduction type."""
        batch = self.batches[month]
        fields = {"month": month, "recipients": len(batch), "gross": sum(row["gross"] for row in batch.values()),
                  "net": sum(row["net"] for row in batch.values())}
        if group_by is not None:
            if group_by != "deduction":
                raise ValueError("unsupported report grouping")
            fields["subtotals"] = self._subtotals(batch)
        return self.mail.document("payment_report", month, "agency/reporting", "支給状況報告書", fields, deliver)

    @staticmethod
    def _subtotals(batch):
        totals = {"collection": 0, "donation": 0}
        for row in batch.values():
            for kind, item in row["adjustments"].items():
                totals[kind] += item["amount"]
        return totals
