"""Revision, termination, unpaid claims and changes to an existing recipient's record."""
import copy
from datetime import timedelta

from . import core, status_review
from .exchange import day, identifier, yen


class Casework:
    def __init__(self, register, mail, required_documents):
        self.register = register
        self.mail = mail
        self.documents = {}
        policies = {"revision": ["revision_request"], "termination": ["termination_filing"], "change": ["change_filing"]}
        policies.update(required_documents or {})
        for kind, names in policies.items():
            if not isinstance(names, (list, tuple)):
                raise ValueError("document policy must list the required types")
            self.documents[kind] = {identifier(name) for name in names}
        self.filings = {}
        self.unpaid = {}
        self.award_receipts = {}

    def _active(self, rid):
        recipient = self.register.recipients[rid]
        if recipient["status"] != status_review.STATUS_ACTIVE:
            raise ValueError("recipient has no active entitlement")
        return recipient

    def _file(self, kind, receipt, rid, on, channel, source_reference, submitted, details):
        self._active(rid)
        identifier(receipt)
        if channel not in ("paper", "online") or receipt in self.filings:
            raise ValueError("invalid channel or duplicate filing")
        if kind not in self.documents:
            raise ValueError("configure the municipality's document checklist for this filing")
        if not isinstance(submitted, list):
            raise ValueError("submitted must list document types")
        row = self._receive(kind, receipt, rid, on, channel, source_reference)
        row.update(submitted=sorted({identifier(s) for s in submitted}), details=copy.deepcopy(details))
        row["documents"] = self._check(kind, receipt, row["submitted"])
        self.filings[receipt] = row
        return copy.deepcopy(row)

    def _receive(self, kind, receipt, rid, on, channel, source_reference):
        if any((old["kind"], old["channel"], old["source_reference"]) == (kind, channel, source_reference)
               for old in self.filings.values()):
            raise ValueError("filing already received")
        return {"kind": kind, "receipt": receipt, "rid": rid, "on": day(on), "channel": channel,
                "source_reference": identifier(source_reference)}

    def _check(self, kind, receipt, submitted):
        missing = sorted(self.documents[kind].difference(submitted))
        return {"kind": kind, "receipt": receipt, "missing": missing, "complete": not missing}

    def _pending(self, kind, receipt, on):
        row = self.filings[receipt]
        if row["kind"] != kind or "decision" in row or day(on) < row["on"]:
            raise ValueError("filing is not pending on this date")
        return row, self._active(row["rid"])

    # 機能ID: 0270231
    # 機能ID: 0270234
    def revision_filing(self, receipt, rid, on, channel, source_reference, submitted, household):
        core._validate_household(household, on)
        if household.get("id") != self._active(rid)["household"]["id"]:
            raise ValueError("revised household does not match the recipient")
        children = [identifier(child["id"]) for child in household["children"]]
        if len(children) != len(set(children)):
            raise ValueError("duplicate child in revised household")
        return self._file("revision", receipt, rid, on, channel, source_reference, submitted, household)

    # 機能ID: 0270235
    # 機能ID: 0270237
    def review_revision(self, receipt, on, approve, reason):
        row, recipient = self._pending("revision", receipt, on)
        history = recipient.get("award_changes", [])
        if history and day(on) < history[-1]["on"]:
            raise ValueError("revision predates the current award")
        check = row["documents"]
        old = core.explain_month(recipient["household"], on)["total"]
        new = core.explain_month(row["details"], on)["total"]
        if type(approve) is not bool or (approve and (not check["complete"] or new == old)):
            raise ValueError("approval needs complete documents and a changed award")
        decision = {"result": "approved" if approve else "rejected", "on": day(on),
                    "reason": identifier(reason), "before": old, "proposed": new}
        row["decision"] = decision
        if approve:
            recipient.setdefault("award_changes", []).append({"on": decision["on"],
                                                              "before": copy.deepcopy(recipient["household"])})
            recipient.update(household=copy.deepcopy(row["details"]), 月額=new)
        return copy.deepcopy(decision)

    def _notice(self, receipt, kind, title, deliver):
        row = self.filings[receipt]
        if row["kind"] != kind or "decision" not in row:
            raise ValueError("a registered decision is required")
        decision = row["decision"]
        return self.mail.document(kind + "_" + decision["result"], receipt, "recipient/" + row["rid"],
                                  title, dict(decision, recipient=row["rid"]), deliver)

    # 機能ID: 0270409
    def revision_notice(self, receipt, deliver=False):
        return self._notice(receipt, "revision", "児童手当　額改定・額改定請求却下 通知書", deliver)

    # 機能ID: 0270241
    def removed_from_register(self, removals, on):
        """Match effective resident-register removals to active recipients and their children."""
        cutoff = day(on)
        removed = {key for key, date in removals.items() if day(date) <= cutoff}
        matches = []
        for rid, rec in sorted(self.register.recipients.items()):
            if rec["status"] == status_review.STATUS_ACTIVE:
                people = {rid} | {child["id"] for child in rec["household"]["children"]}
                matches.extend({"recipient": rid, "removed": person} for person in sorted(people & removed))
        return matches

    # 機能ID: 0270242
    def termination_age(self, since, on):
        start, end = core.to_date(since), core.to_date(on)
        if start > end:
            raise ValueError("invalid selection period")
        result = []
        for rid, rec in sorted(self.register.recipients.items()):
            if rec["status"] != status_review.STATUS_ACTIVE:
                continue
            for child in rec["household"]["children"]:
                if core.is_child(child, start - timedelta(days=1)) and not core.is_child(child, end):
                    result.append({"recipient": rid, "child": child["id"]})
        return result

    # 機能ID: 0270244
    # 機能ID: 0270245
    def termination_filing(self, receipt, rid, on, channel, source_reference, submitted, cause, effective):
        return self._file("termination", receipt, rid, on, channel, source_reference, submitted,
                          {"cause": identifier(cause), "effective": day(effective)})

    # 機能ID: 0270246
    def terminate(self, receipt, on):
        row, rec = self._pending("termination", receipt, on)
        if not row["documents"]["complete"] or row["details"]["effective"] > day(on):
            raise ValueError("termination needs complete documents and an effective cause")
        decision = dict(row["details"], result="terminated", on=day(on))
        row["decision"] = decision
        rec.update(status=status_review.STATUS_EXTINGUISHED, 消滅日=decision["effective"], 消滅事由=decision["cause"])
        return copy.deepcopy(decision)

    # 機能ID: 0270419
    def termination_notice(self, receipt, deliver=False):
        return self._notice(receipt, "termination", "児童手当支給事由消滅通知書", deliver)

    # 機能ID: 0270220
    def termination_export(self, receipt):
        row = self.filings[receipt]
        if row["kind"] != "termination" or "decision" not in row:
            raise ValueError("a termination decision is required")
        return {"受付番号": receipt, "受給者番号": row["rid"], "資格": "消滅",
                "消滅日": row["decision"]["effective"], "事由": row["decision"]["cause"]}

    # 機能ID: 0270254
    def unpaid_filing(self, claim, termination, claimant, amount, period):
        ended = self.termination_export(termination)
        identifier(claim)
        month = core.month_start(period + "-01").strftime("%Y-%m")
        if claim in self.unpaid or month > ended["消滅日"][:7]:
            raise ValueError("duplicate claim or period after termination")
        self.unpaid[claim] = {"recipient": ended["受給者番号"], "claimant": identifier(claimant),
                              "termination": termination, "claimed": yen(amount), "period": month}
        return copy.deepcopy(self.unpaid[claim])

    # 機能ID: 0270256
    def unpaid_decision(self, claim, award, reason, on):
        row = self.unpaid[claim]
        if ("result" in row or type(award) is not int or not 0 <= award <= row["claimed"] or
                day(on) < self.filings[row["termination"]]["decision"]["on"]):
            raise ValueError("invalid unpaid decision")
        if award and any(other.get("award", 0) and (other["recipient"], other["period"]) ==
                         (row["recipient"], row["period"]) for other in self.unpaid.values()):
            raise ValueError("an unpaid award is already registered for this period")
        row.update(result="approved" if award else "rejected", award=award, reason=identifier(reason), on=day(on))
        return copy.deepcopy(row)

    # 機能ID: 0270422
    def unpaid_notice(self, claim, deliver=False):
        row = self.unpaid[claim]
        if "result" not in row:
            raise ValueError("unpaid claim is pending")
        packet = self.mail.document("unpaid_" + row["result"], claim, "recipient/" + row["claimant"],
                                    "未支払児童手当　支給決定・請求却下通知書", row)
        if type(deliver) is not bool:
            raise ValueError("deliver must be a boolean")
        return self._deliver_unpaid(packet) if deliver else packet

    def _deliver_unpaid(self, packet):
        received = self.mail.deliver(packet)
        if packet["kind"] == "unpaid_approved":
            self.award_receipts[packet["subject"]] = received["receipt"]["digest"]
        return received

    # 機能ID: 0270256
    def unpaid_handoff(self, claim):
        row = self.unpaid[claim]
        if row.get("result") != "approved" or claim not in self.award_receipts:
            raise ValueError("handoff requires an acknowledged unpaid award notice")
        return self.mail.document("unpaid_payout", claim, "agency/payments", "未支払支給情報",
                                  {"payee": row["claimant"], "amount": row["award"], "period": row["period"]}, True)

    # 機能ID: 0270423
    def change_candidates(self, registry):
        matches = []
        for rid, details in sorted(registry.items()):
            rec = self.register.recipients.get(rid)
            if rec is not None and rec["status"] == status_review.STATUS_ACTIVE:
                changes = self._differences(rec, details)
                if changes:
                    matches.append({"recipient": rid, "changes": changes})
        return matches

    @staticmethod
    def _differences(rec, details):
        if not isinstance(details, dict) or not details or details.keys() - {"district", "account_ref", "contact_ref"}:
            raise ValueError("invalid fields in recipient change")
        return {key: {"before": rec.get(key), "after": identifier(value)} for key, value in details.items()
                if rec.get(key) != value}

    # 機能ID: 0270261
    # 機能ID: 0270262
    def change_filing(self, receipt, rid, on, channel, source_reference, submitted, changes):
        self._differences(self._active(rid), changes)
        return self._file("change", receipt, rid, on, channel, source_reference, submitted, changes)

    # 機能ID: 0270263
    def administrative_change(self, rid, registry_values, source_reference, on, apply=False):
        if type(apply) is not bool:
            raise ValueError("apply must be a boolean")
        rec = self._active(rid)
        changes = self._differences(rec, registry_values)
        if not changes:
            raise ValueError("no registry change to review")
        review = {"recipient": rid, "source_reference": identifier(source_reference), "changes": changes,
                  "reviewed_on": day(on)}
        if apply:
            rec.update(registry_values)
            rec.setdefault("registry_updates", []).append(copy.deepcopy(review))
        return review

    def change_review(self, receipt, on, registry_values):
        row, rec = self._pending("change", receipt, on)
        changes = self._differences(rec, row["details"])
        verified = row["documents"]["complete"] and bool(changes) and all(
            registry_values.get(field) == value for field, value in row["details"].items())
        return {"verified": verified, "changes": changes, "recipient": row["rid"]}

    # 機能ID: 0270261
    def post_change(self, receipt, on, registry_values):
        reviewed = self.change_review(receipt, on, registry_values)
        if not reviewed["verified"]:
            raise ValueError("change does not match documents and source record")
        row = self.filings[receipt]
        self.register.recipients[row["rid"]].update(row["details"])
        row["decision"] = dict(reviewed, on=day(on))
        return copy.deepcopy(row["decision"])
