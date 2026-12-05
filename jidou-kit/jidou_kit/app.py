"""窓口 (Madoguchi): the one product entry point. JSON in, JSON out; every adopted mapped function, nothing else.

`OPERATIONS` maps an operation name to the exact `ref` / `entrypoint` string of its function in mapping.json. An
operation resolves only through that table; an unknown name is refused, never looked up on a module or object.
`Madoguchi` owns one instance of each ledger the mapped functions live on, so state flows between steps: a claim
registered at intake can be held, completed, reviewed and decided, and an approved claim can be reviewed as a 受給者.

Request: {"op": <name>, "args": {...}}. Response: {"ok": true, "result": <JSON>} or {"ok": false, "error": <message>}.
Dates go in and come out as ISO strings. Synthetic structured JSON only; stdlib only, no network, no model.

Adapters (inside `dispatch`, never a public function), and why each op needs one:
  intake                      runs `intake.process_envelope(envelope, ledger=self.intake)`, the online front door
                              (its mapped function is `import_online_application`, which process_envelope calls).
  import_online_application   the ledger argument is a Python object: the 窓口's own IntakeLedger is passed.
  fetch_tenshutsu             the 住民基本台帳 link is a Python callable: built from a JSON table
                              `juki` = {kind: {key: record}}.
  check_application           optional `receipt_no` (+ `submitted_on`): the documents of the claim's active
                              返戻・保留 now in `application.submitted` are recorded as submitted
                              (IntakeLedger.record_submission, same 機能ID); the hold is released once none remains.
  decide                      optional `case` (+ `opened_on`) opens the review first (ReviewLedger.open_review, same
                              機能ID); a claim known to intake must be 審査中 there (no decision while a defect
                              remains) and the result is recorded on it (IntakeLedger.record_decision); with
                              `現況届` ("要" / "不要") an approved claim becomes a 受給者 for 現況審査, keyed by 受付番号.
"""
import copy
import inspect
from datetime import date

from . import casework, declarations, exchange, settlement
from . import intake, payment, reassessment, review, status, status_review, third_child

OPERATIONS = {
    # 1.1 認定請求受付
    "intake": "jidou_kit/intake.py:import_online_application",
    "import_online_application": "jidou_kit/intake.py:import_online_application",
    "register_claim": "jidou_kit/intake.py:IntakeLedger.register_claim",
    "set_dates": "jidou_kit/intake.py:IntakeLedger.set_dates",
    "judge_15day_rule": "jidou_kit/intake.py:judge_15day_rule",
    "monthly_amount": "jidou_kit/intake.py:monthly_amount",
    "check_application": "jidou_kit/intake.py:check_application",
    "notice_check": "jidou_kit/intake.py:notice_check",
    "render_hold_notice": "jidou_kit/intake.py:render_hold_notice",
    "render_hold_info": "jidou_kit/intake.py:render_hold_info",
    "hold_list": "jidou_kit/intake.py:IntakeLedger.hold_list",
    "render_shortage_letter": "jidou_kit/intake.py:IntakeLedger.render_shortage_letter",
    "letters_due": "jidou_kit/intake.py:IntakeLedger.letters_due",
    "hold_summary": "jidou_kit/intake.py:IntakeLedger.hold_summary",
    "withdraw": "jidou_kit/intake.py:IntakeLedger.withdraw",
    "claimant_list": "jidou_kit/intake.py:IntakeLedger.claimant_list",
    "status_list": "jidou_kit/intake.py:IntakeLedger.status_list",
    "set_category": "jidou_kit/intake.py:IntakeLedger.set_category",
    "render_claim_form": "jidou_kit/intake.py:IntakeLedger.render_claim_form",
    "fetch_tenshutsu": "jidou_kit/intake.py:IntakeLedger.fetch_tenshutsu",
    "search_moves": "jidou_kit/intake.py:IntakeLedger.search_moves",
    # 1.2 認定審査
    "review_documents": "jidou_kit/review.py:review_documents",
    "examine": "jidou_kit/review.py:examine",
    "income_status_warning": "jidou_kit/review.py:income_status_warning",
    "decide": "jidou_kit/review.py:ReviewLedger.decide",
    "assign_number": "jidou_kit/review.py:ReviewLedger.assign_number",
    "assign_manual_number": "jidou_kit/review.py:ReviewLedger.assign_manual_number",
    "tax_missing": "jidou_kit/review.py:ReviewLedger.tax_missing",
    "review_history": "jidou_kit/review.py:ReviewLedger.review_history",
    # 1.3 認定結果通知等出力
    "decision_notice": "jidou_kit/review.py:ReviewLedger.decision_notice",
    "certification_export": "jidou_kit/review.py:ReviewLedger.certification_export",
    "annual_review_notice": "jidou_kit/declarations.py:Declarations.review_notice",
    # 2.3 額改定要件審査
    "revision_explain": "jidou_kit/reassessment.py:revision_explain",
    "batch_revise": "jidou_kit/reassessment.py:batch_revise",
    # 2.5 第三子加算
    "required_documents": "jidou_kit/third_child.py:required_documents",
    "kakuninsho_register": "jidou_kit/third_child.py:KakuninshoLedger.register",
    "breakdown_at_sibling_cap": "jidou_kit/third_child.py:breakdown_at_sibling_cap",
    "batch_revise_at_sibling_cap": "jidou_kit/third_child.py:batch_revise_at_sibling_cap",
    "breakdown_at_child_cap": "jidou_kit/third_child.py:breakdown_at_child_cap",
    "batch_revise_at_child_cap": "jidou_kit/third_child.py:batch_revise_at_child_cap",
    # 5.2 現況届受付
    "status_register": "jidou_kit/status.py:StatusLedger.register",
    "status_amend": "jidou_kit/status.py:StatusLedger.amend",
    "status_import_online": "jidou_kit/status.py:StatusLedger.import_online",
    "status_decide_import": "jidou_kit/status.py:StatusLedger.decide_import",
    "status_check_punch": "jidou_kit/status.py:StatusLedger.check_punch",
    "status_import_punch": "jidou_kit/status.py:StatusLedger.import_punch",
    "status_export_errors": "jidou_kit/status.py:StatusLedger.export_errors",
    # 5.3 現況審査
    "review_month": "jidou_kit/status_review.py:review_month",
    "auto_review": "jidou_kit/status_review.py:StatusReviewLedger.auto_review",
    "review_submitted": "jidou_kit/status_review.py:StatusReviewLedger.review_submitted",
    "change_list": "jidou_kit/status_review.py:StatusReviewLedger.change_list",
    "spouse_higher_income_list": "jidou_kit/status_review.py:StatusReviewLedger.spouse_higher_income_list",
    "extinguish_over_limit": "jidou_kit/status_review.py:StatusReviewLedger.extinguish_over_limit",
    # 6.2 支払額算定
    "payment_explain": "jidou_kit/payment.py:explain",
    "payment_amount": "jidou_kit/payment.py:payment_amount",
    # Filings and decisions
    "revision_filing": "jidou_kit/casework.py:Casework.revision_filing",
    "review_revision": "jidou_kit/casework.py:Casework.review_revision",
    "revision_notice": "jidou_kit/casework.py:Casework.revision_notice",
    "removed_from_register": "jidou_kit/casework.py:Casework.removed_from_register",
    "termination_age": "jidou_kit/casework.py:Casework.termination_age",
    "termination_filing": "jidou_kit/casework.py:Casework.termination_filing",
    "terminate": "jidou_kit/casework.py:Casework.terminate",
    "termination_notice": "jidou_kit/casework.py:Casework.termination_notice",
    "termination_export": "jidou_kit/casework.py:Casework.termination_export",
    "unpaid_filing": "jidou_kit/casework.py:Casework.unpaid_filing",
    "unpaid_decision": "jidou_kit/casework.py:Casework.unpaid_decision",
    "unpaid_notice": "jidou_kit/casework.py:Casework.unpaid_notice",
    "unpaid_handoff": "jidou_kit/casework.py:Casework.unpaid_handoff",
    "change_candidates": "jidou_kit/casework.py:Casework.change_candidates",
    "administrative_change": "jidou_kit/casework.py:Casework.administrative_change",
    "change_filing": "jidou_kit/casework.py:Casework.change_filing",
    "post_change": "jidou_kit/casework.py:Casework.post_change",
    # Payment accounting
    "hold_payment": "jidou_kit/settlement.py:Settlement.hold_payment",
    "hold_notice": "jidou_kit/settlement.py:Settlement.hold_notice",
    "select_payees": "jidou_kit/settlement.py:Settlement.select_payees",
    "collect": "jidou_kit/settlement.py:Settlement.collect",
    "donate": "jidou_kit/settlement.py:Settlement.donate",
    "deduction_notice": "jidou_kit/settlement.py:Settlement.deduction_notice",
    "disbursement": "jidou_kit/settlement.py:Settlement.disbursement",
    "receive_failures": "jidou_kit/settlement.py:Settlement.receive_failures",
    "correct_account": "jidou_kit/settlement.py:Settlement.correct_account",
    "retry_transfer": "jidou_kit/settlement.py:Settlement.retry_transfer",
    "payment_report": "jidou_kit/settlement.py:Settlement.payment_report",
    # Annual declarations
    "declaration_request": "jidou_kit/declarations.py:Declarations.request",
    "declaration_reminder": "jidou_kit/declarations.py:Declarations.reminder",
    "declaration_suspend": "jidou_kit/declarations.py:Declarations.suspend",
    "declaration_expire": "jidou_kit/declarations.py:Declarations.expire",
    "declaration_decision_notice": "jidou_kit/declarations.py:Declarations.decision_notice",
}

UNKNOWN_OPERATION = "unknown_operation"
_MODULES = {m.__name__.rsplit(".", 1)[1]: m
            for m in (intake, payment, reassessment, review, status, status_review, third_child, casework, settlement, declarations)}
# The ledger class a mapped method lives on -> the Madoguchi attribute holding its one instance.
_LEDGERS = {"IntakeLedger": "intake", "ReviewLedger": "review", "StatusLedger": "status",
            "StatusReviewLedger": "status_review", "KakuninshoLedger": "kakuninsho",
            "Casework": "casework", "Settlement": "settlement", "Declarations": "declarations"}


def _jsonable(value):
    """Plain JSON values: dates as ISO strings, tuples as lists, dict keys as strings."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError("not JSON-safe: %r" % (type(value),))


def _error(message, **extra):
    return dict({"ok": False, "error": message}, **extra)


class Madoguchi:
    """The 窓口: one instance of each ledger, and `dispatch` as the only way in."""

    def __init__(self, *, mailboxes=None, required_documents=None, postal_receipts=None):
        self.intake = intake.IntakeLedger()
        self.review = review.ReviewLedger()
        self.status = status.StatusLedger()
        self.status_review = status_review.StatusReviewLedger()
        self.kakuninsho = third_child.KakuninshoLedger()
        mail = exchange.Correspondence(mailboxes)
        self.mail = mail
        self.post = exchange.TrackedPost(mail, postal_receipts)
        self.casework = casework.Casework(self.status_review, mail, required_documents)
        self.settlement = settlement.Settlement(self.status_review, mail)
        self.declarations = declarations.Declarations(self.status_review, self.status, self.settlement, mail)
        # Bound once from OPERATIONS; dispatch only ever looks names up in this table.
        self._targets = {op: self._bind(ref) for op, ref in OPERATIONS.items()}
        self._adapters = {"intake": self._adapt_intake,
                          "import_online_application": self._adapt_import_online_application,
                          "fetch_tenshutsu": self._adapt_fetch_tenshutsu,
                          "check_application": self._adapt_check_application,
                          "decide": self._adapt_decide,
                          "status_register": self._adapt_status_register,
                          "render_hold_notice": self._adapt_hold_notice,
                          "decision_notice": self._adapt_decision_notice}

    def _bind(self, ref):
        path, qualname = ref.split(":")
        module = _MODULES[path.rsplit("/", 1)[1][:-len(".py")]]
        owner, _, name = qualname.rpartition(".")
        return getattr(getattr(self, _LEDGERS[owner]) if owner else module, name)

    def dispatch(self, request):
        """{"op", "args"} -> {"ok": true, "result"} | {"ok": false, "error"}."""
        if not isinstance(request, dict) or not isinstance(request.get("op"), str):
            return _error("invalid_request: expected {\"op\": <name>, \"args\": {...}}")
        op = request["op"]
        if op not in OPERATIONS:
            return _error(UNKNOWN_OPERATION)
        args = request.get("args", {})
        if not isinstance(args, dict):
            return _error("invalid_request: args must be an object")
        args = copy.deepcopy(args)
        try:
            adapter = self._adapters.get(op)
            result = adapter(self._targets[op], args) if adapter else self._call(self._targets[op], args)
        except (_InvalidArguments, TypeError, AttributeError) as exc:  # JSON of the wrong shape (a list as household)
            return _error("invalid_arguments: %s" % exc)
        except review.ReviewError as exc:
            return _error(str(exc), findings=_jsonable(exc.findings))
        except KeyError as exc:
            return _error(f"not_found: {exc.args[0] if exc.args else exc}")
        except ValueError as exc:  # every module's domain errors (OutOfDomain, EnvelopeError, ...) are ValueErrors
            return _error(str(exc))
        return {"ok": True, "result": _jsonable(result)}

    @staticmethod
    def _call(target, args):
        try:
            inspect.signature(target).bind(**args)
        except TypeError as exc:
            raise _InvalidArguments(str(exc))
        return target(**args)

    # ------------------------------------------------------------------ adapters (see the module docstring)
    def _adapt_intake(self, target, args):
        envelope = args.pop("envelope", None)
        if args:
            raise _InvalidArguments("intake takes only envelope")
        response, _ = intake.process_envelope(envelope, ledger=self.intake)
        receipt_no = envelope["shinsei"]["受付番号"]
        return {"受付番号": receipt_no, "response": response,
                "notices": self.intake.claims[receipt_no].get("notices", [])}

    def _adapt_import_online_application(self, target, args):
        return self._call(target, dict(args, ledger=self.intake))

    def _adapt_fetch_tenshutsu(self, target, args):
        table = args.pop("juki", None)
        if not isinstance(table, dict):
            raise _InvalidArguments("juki must be {kind: {key: record}}")
        return self._call(target, dict(args, juki=lambda kind, key: (table.get(kind) or {}).get(key)))

    def _adapt_check_application(self, target, args):
        receipt_no = args.pop("receipt_no", None)
        submitted_on = args.pop("submitted_on", None)
        result = self._call(target, args)
        if receipt_no is not None:
            claim = self.intake.get_claim(receipt_no)
            hold = claim["hold"]
            if hold is None or hold["解除日"] is not None:
                raise ValueError("no active 返戻・保留 for %s" % receipt_no)
            now = set(args["application"].get("submitted", []))
            for doc in hold["不備書類種別"]:
                if doc["提出状況"] == "未提出" and doc["type"] in now:
                    self.intake.record_submission(receipt_no, doc["type"], submitted_on or args["as_of"])
        return result

    def _adapt_hold_notice(self, target, args):
        if "receipt_no" not in args:
            return self._call(target, args)
        return self._hold_document(**args)

    def _hold_document(self, receipt_no, deliver=False):
        record = self.intake.get_claim(receipt_no)
        if record["status"] != intake.STATUS_HOLD or not record.get("addressee"):
            raise ValueError("an active hold with a registered addressee is required")
        hold = record["hold"]
        missing = [doc for doc in hold["不備書類種別"] if doc["提出状況"] == "未提出"]
        fields = {"receipt": receipt_no, "missing": [doc["type"] for doc in missing],
                  "text": intake.render_hold_notice(dict(hold, 不備書類種別=missing))}
        return self.mail.document("intake_hold", receipt_no, "recipient/" + record["addressee"],
                                  intake.HOLD_NOTICE_TITLE, fields, deliver)

    def _adapt_decision_notice(self, target, args):
        post = args.pop("post", False)
        if type(post) is not bool:
            raise ValueError("post must be a boolean")
        notice = self._call(target, args)
        if post:
            receipt = args["receipt_no"]
            claimant = self.review.records[receipt]["case"]["請求者番号"]
            return self.post.send(receipt, claimant, notice)
        return notice

    def _adapt_status_register(self, target, args):
        declaration = args.pop("declaration", None)
        if declaration is not None and (not isinstance(declaration, dict) or set(declaration) != {"rid", "year"}):
            raise ValueError("declaration must identify a recipient and filing year")
        row = self._call(target, args)
        if declaration is not None:
            try:
                self.declarations.mark_received(receipt=row["受付番号"], **declaration)
            except (KeyError, TypeError, ValueError):
                self.status.delete(row["受付番号"])
                raise
        return row

    def _adapt_decide(self, target, args):
        case = args.pop("case", None)
        opened_on = args.pop("opened_on", None)
        todoke = args.pop("現況届", None)
        receipt_no = args.get("receipt_no")
        if todoke not in (None, status_review.TODOKE_REQUIRED, status_review.TODOKE_NOT_REQUIRED):
            raise ValueError("現況届 must be 要 or 不要")
        if receipt_no in self.intake.claims:
            state = self.intake.get_claim(receipt_no)["status"]
            if state != intake.STATUS_REVIEW:
                raise ValueError("%s is %s at intake; a decision needs %s" % (receipt_no, state, intake.STATUS_REVIEW))
        if case is not None and receipt_no not in self.review.records:
            self.review.open_review(receipt_no, case, opened_on or args.get("on"))
        record = self._call(target, args)
        if receipt_no in self.intake.claims:
            approved = record["審査結果"] == review.RESULT_APPROVED
            self.intake.record_decision(receipt_no, intake.STATUS_APPROVED if approved else intake.STATUS_REJECTED,
                                        record["認定年月日"])
        if todoke is not None and record["審査結果"] == review.RESULT_APPROVED:
            self.status_review.add_recipient({"受給者番号": receipt_no, "現況届": todoke,
                                              "household": record["case"]["application"]["household"]})
            self.status_review.recipients[receipt_no]["支給開始年月"] = record["支給開始年月"]
        return record


class _InvalidArguments(Exception):
    """The request's args do not fit the operation's parameters."""
