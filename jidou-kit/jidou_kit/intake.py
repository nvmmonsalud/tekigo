"""1.1 認定請求受付 (児童手当 v1.1, general): the intake checker.

Synthetic application in (the 申請管理 envelope), required documents per household, 返戻・保留 with the missing
document types, and no approval while a defect remains: this module has no approval path at all (1.2 認定審査 is
another work item). In-memory ledger only; no database, network or model call.
"""
import copy
from datetime import date, timedelta

from . import core

STATUS_REVIEW = "審査中"
STATUS_HOLD = "認定保留"
STATUS_WITHDRAWN = "取下げ"
# 児童手当法第8条第3項: a claim made within 15 days after the day the reason (birth, move) occurred is treated as made
# on that day. The number is the rule's own name in 機能ID 0270199 (「15日特例」); it is not a law.json parameter.
TOKUREI_DAYS = 15
CLAIM_FIELDS = ("請求年月日", "請求事由", "請求事由年月日", "請求者", "配偶者等", "児童", "年金種別",
                "請求者連絡先", "申請方法", "システム共通コード", "household")
JUKI_LINKED_FIELDS = ("請求者", "配偶者等", "児童")


def _iso(value):
    return core.to_date(value).isoformat()


def _add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def _next_month(d):
    return _add_months(date(d.year, d.month, 1), 1).strftime("%Y-%m")


# 機能ID: 0270201
def monthly_amount(household, as_of):
    """支給額 for the month containing as_of: 支給対象 / 算定対象 by age band and birth order (law.json)."""
    return core.explain_month(household, as_of)["total"]


# 機能ID: 0270201
def explain(household, as_of):
    """Per child: rank (算定対象 order), payable (支給対象) and amount; plus the month total."""
    return core.explain_month(household, as_of)


# 機能ID: 0270203
def check_application(application, as_of):
    """Documents a 認定請求 on as_of must attach vs those submitted: accept, or hold with the missing types."""
    return core.check_documents(application, as_of)


# 機能ID: 0270199
def judge_15day_rule(event_date, submitted_date, manual=None):
    """15日特例: submitted within TOKUREI_DAYS after the 事由発生日 -> payment from the month after the event.

    `manual` (True/False) overrides the automatic judgment, as the requirement allows; the automatic result is kept.
    """
    event, submitted = core.to_date(event_date), core.to_date(submitted_date)
    if submitted < event:
        raise ValueError("申請書類提出日 is before 事由発生日")
    deadline = event + timedelta(days=TOKUREI_DAYS)
    automatic = submitted <= deadline
    if manual is not None and type(manual) is not bool:
        raise ValueError("manual must be a bool or None")
    applies = automatic if manual is None else manual
    return {"automatic": automatic, "applies": applies, "manual": manual is not None,
            "deadline": deadline.isoformat(), "payment_start": _next_month(event if applies else submitted)}


def _hold_notice_text(hold):
    lines = ["児童手当・特例給付　関係書類 返戻・保留 通知書", "",
             "受付番号: %s" % hold["受付番号"], "返戻保留日: %s" % hold["返戻保留日"],
             "返戻保留事由: %s" % hold["返戻保留事由"], "", "次の書類が不足しています。提出してください。"]
    for doc in hold["不備書類種別"]:
        lines.append("・%s（%s）" % (doc["label"], doc["type"]))
    lines.append("")
    lines.append("書類が揃うまで認定は行いません。")
    return "\n".join(lines)


# 機能ID: 0270204
def render_hold_notice(hold):
    """「児童手当・特例給付　関係書類 返戻・保留 通知書」 for one 返戻・保留 record (plain text; no personal data)."""
    return _hold_notice_text(hold)


# 機能ID: 0270209
def render_hold_info(hold):
    """「関係書類返戻・保留情報」: the registered 返戻・保留 items, output when the hold is registered."""
    rows = ["関係書類返戻・保留情報", "受付番号: %s" % hold["受付番号"], "返戻保留日: %s" % hold["返戻保留日"],
            "返戻保留事由: %s" % hold["返戻保留事由"]]
    for doc in hold["不備書類種別"]:
        rows.append("不備書類種別: %s 提出状況: %s" % (doc["type"], doc["提出状況"]))
    return "\n".join(rows)


class IntakeLedger:
    """請求情報, 返戻・保留, 取下げ and the notices issued, keyed by 受付番号."""

    def __init__(self):
        self.claims = {}
        self.history = []

    # ------------------------------------------------------------------ 請求情報 (0270196)
    # 機能ID: 0270196
    def register_claim(self, receipt_no, claim, juki_linked=False):
        """Register a new 認定請求. `juki_linked`: 請求者/配偶者等/児童 come from 住民記録 and are not edited here."""
        if receipt_no in self.claims:
            raise ValueError("already registered: %s" % receipt_no)
        unknown = [k for k in claim if k not in CLAIM_FIELDS]
        if unknown:
            raise ValueError("unknown claim fields %s" % unknown)
        for key in ("請求年月日", "請求事由年月日"):
            if key in claim:
                _iso(claim[key])
        record = {"受付番号": receipt_no, "claim": copy.deepcopy(claim), "juki_linked": bool(juki_linked),
                  "status": STATUS_REVIEW, "dates": None, "hold": None, "withdrawal": None, "letters": []}
        self.claims[receipt_no] = record
        return copy.deepcopy(record)

    # 機能ID: 0270196
    def update_claim(self, receipt_no, changes):
        record = self._get(receipt_no)
        unknown = [k for k in changes if k not in CLAIM_FIELDS]
        if unknown:
            raise ValueError("unknown claim fields %s" % unknown)
        if record["juki_linked"] and any(k in JUKI_LINKED_FIELDS for k in changes):
            raise ValueError("住民記録 linked fields are not edited in 児童手当")
        record["claim"].update(copy.deepcopy(changes))
        return copy.deepcopy(record)

    # 機能ID: 0270196
    def delete_claim(self, receipt_no):
        self._get(receipt_no)
        del self.claims[receipt_no]

    # 機能ID: 0270196
    def get_claim(self, receipt_no):
        return copy.deepcopy(self._get(receipt_no))

    def _get(self, receipt_no):
        if receipt_no not in self.claims:
            raise KeyError(receipt_no)
        return self.claims[receipt_no]

    # ------------------------------------------------------------------ 事由発生日 / 申請書類提出日 (0270199, 0270200)
    # 機能ID: 0270200
    def set_dates(self, receipt_no, event_date, submitted_date, registered_on, reason=None, manual_15day=None):
        """Register (or correct) 事由発生日 and 申請書類提出日, retroactively allowed; a correction needs a 修正事由."""
        record = self._get(receipt_no)
        event, submitted, today = core.to_date(event_date), core.to_date(submitted_date), core.to_date(registered_on)
        if event > today or submitted > today:
            raise ValueError("dates cannot be later than the registration date")
        previous = record["dates"]
        if previous is not None and not reason:
            raise ValueError("a correction needs 申請書類提出日修正事由")
        judgment = judge_15day_rule(event.isoformat(), submitted.isoformat(), manual_15day)
        record["dates"] = {"事由発生日": event.isoformat(), "申請書類提出日": submitted.isoformat(),
                           "登録日": today.isoformat(), "修正事由": reason, "15日特例": judgment}
        self.history.append({"受付番号": receipt_no, "change": "dates", "before": previous,
                             "after": copy.deepcopy(record["dates"])})
        return copy.deepcopy(record["dates"])

    # ------------------------------------------------------------------ 返戻・保留 (0270203)
    # 機能ID: 0270203
    def register_hold(self, receipt_no, hold_date, reason, missing, as_of):
        """Register a 返戻・保留 with the 不備書類種別 (each 未提出). The claim stays 認定保留 until released.

        At most one active hold per claim: a second one is rejected, so no unsubmitted 不備書類 can be dropped by a
        replacement. A new hold after a release is allowed; the released hold is kept in `history`.
        """
        record = self._get(receipt_no)
        if not missing:
            raise ValueError("a 返戻・保留 needs at least one 不備書類種別")
        if record["withdrawal"] is not None:
            raise ValueError("%s is withdrawn (取下げ)" % receipt_no)
        previous = record["hold"]
        if previous is not None and previous["解除日"] is None:
            raise ValueError("%s already has an active 返戻・保留; its 不備書類 stay until submitted" % receipt_no)
        hold = {"受付番号": receipt_no, "返戻保留日": _iso(hold_date), "返戻保留事由": reason,
                "不備書類種別": [{"type": t, "label": core.document_label(t, as_of), "提出状況": "未提出",
                                "提出日": None} for t in sorted(missing)],
                "督促年月日": [], "解除日": None}
        record["hold"] = hold
        record["status"] = STATUS_HOLD
        self.history.append({"受付番号": receipt_no, "change": "hold", "before": copy.deepcopy(previous),
                             "after": copy.deepcopy(hold)})
        return copy.deepcopy(hold)

    # 機能ID: 0270203
    def record_submission(self, receipt_no, doc_type, on):
        """提出状況: mark one missing document submitted; when none remains, the 返戻・保留 is released."""
        hold = self._active_hold(receipt_no)
        for doc in hold["不備書類種別"]:
            if doc["type"] == doc_type:
                doc["提出状況"], doc["提出日"] = "提出済", _iso(on)
                break
        else:
            raise ValueError("%s is not a 不備書類種別 of this hold" % doc_type)
        if all(d["提出状況"] == "提出済" for d in hold["不備書類種別"]):
            self.release_hold(receipt_no, on)
        return copy.deepcopy(hold)

    # 機能ID: 0270203
    def release_hold(self, receipt_no, on):
        """解除: only once every 不備書類 is submitted. No defect may remain when the claim leaves 認定保留."""
        hold = self._active_hold(receipt_no)
        if any(d["提出状況"] != "提出済" for d in hold["不備書類種別"]):
            raise ValueError("documents still missing; the 返戻・保留 stays")
        hold["解除日"] = _iso(on)
        self.claims[receipt_no]["status"] = STATUS_REVIEW
        return copy.deepcopy(hold)

    # 機能ID: 0270203
    def record_reminder(self, receipt_no, on):
        """督促年月日."""
        hold = self._active_hold(receipt_no)
        hold["督促年月日"].append(_iso(on))
        return list(hold["督促年月日"])

    def _active_hold(self, receipt_no):
        """The claim's open hold. 取下げ is terminal: a withdrawn claim's hold is history and cannot be updated."""
        record = self._get(receipt_no)
        if record["withdrawal"] is not None:
            raise ValueError("%s is withdrawn (取下げ); its 返戻・保留 is closed" % receipt_no)
        hold = record["hold"]
        if hold is None or hold["解除日"] is not None or record["status"] != STATUS_HOLD:
            raise ValueError("no active 返戻・保留 for %s" % receipt_no)
        return hold

    # ------------------------------------------------------------------ 取下げ (0270210)
    # 機能ID: 0270210
    def withdraw(self, receipt_no, on, reason):
        """申請取下げ登録: 申請取下げ登録日 and 申請取下げ事由."""
        record = self._get(receipt_no)
        if not reason:
            raise ValueError("申請取下げ事由 is required")
        if record["withdrawal"] is not None:
            raise ValueError("already withdrawn")
        record["withdrawal"] = {"申請取下げ登録日": _iso(on), "申請取下げ事由": reason}
        record["status"] = STATUS_WITHDRAWN
        return copy.deepcopy(record["withdrawal"])

    # ------------------------------------------------------------------ lists and letters (optional IDs)
    # 機能ID: 0270197
    def claimant_list(self):
        """「児童手当認定請求者一覧」: one row per 認定請求 (synthetic ids only)."""
        rows = ["受付番号,請求年月日,請求事由,申請方法"]
        for no in sorted(self.claims):
            c = self.claims[no]["claim"]
            rows.append(",".join([no, c.get("請求年月日", ""), c.get("請求事由", ""), c.get("申請方法", "")]))
        return "\n".join(rows)

    # 機能ID: 0270198
    def status_list(self):
        """審査の状況 per 請求者 (審査中 / 認定保留 / 取下げ)."""
        return [{"受付番号": no, "status": self.claims[no]["status"]} for no in sorted(self.claims)]

    # 機能ID: 0270205
    def hold_list(self):
        """「返戻・保留対象者一覧」: every claim currently 認定保留, with its outstanding 不備書類種別."""
        rows = []
        for no in sorted(self.claims):
            record = self.claims[no]
            hold = record["hold"]
            if record["status"] == STATUS_HOLD and hold and hold["解除日"] is None:
                rows.append({"受付番号": no, "返戻保留日": hold["返戻保留日"],
                             "不備書類種別": [d["type"] for d in hold["不備書類種別"] if d["提出状況"] != "提出済"]})
        return rows

    # 機能ID: 0270206
    def render_shortage_letter(self, receipt_no, on):
        """「不足書類等の提出について」 to a claimant on 返戻・保留; each issue is counted (0270208)."""
        hold = self._active_hold(receipt_no)
        letters = self.claims[receipt_no]["letters"]
        letters.append(_iso(on))
        pending = [d for d in hold["不備書類種別"] if d["提出状況"] != "提出済"]
        lines = ["不足書類等の提出について（第%d回）" % len(letters), "受付番号: %s" % receipt_no,
                 "発行日: %s" % _iso(on), "次の書類を提出してください。"]
        lines += ["・%s" % d["label"] for d in pending]
        return "\n".join(lines)

    # 機能ID: 0270207
    def letters_due(self, on, schedule_months):
        """Holds due for their next 「不足書類等の提出について」 on `on`.

        schedule_months: the city's setting, months after the 返戻保留日 for the 1st, 2nd, ... letter (e.g. [1, 2]).
        Returns [{受付番号, 回, 申請書類提出期限日}] for every hold whose next letter's date has arrived.
        """
        if not schedule_months or any(type(m) is not int or m < 0 for m in schedule_months):
            raise ValueError("schedule_months must be non-negative month offsets")
        today, due = core.to_date(on), []
        for row in self.hold_list():
            sent = len(self.claims[row["受付番号"]]["letters"])
            if sent >= len(schedule_months):
                continue
            base = core.to_date(row["返戻保留日"])
            when = _add_months(base, schedule_months[sent])
            if when <= today:
                due.append({"受付番号": row["受付番号"], "回": sent + 1, "申請書類提出期限日": when.isoformat()})
        return due

    # 機能ID: 0270208
    def hold_summary(self, receipt_no, on):
        """How long the claim has been on 返戻・保留 and how many notices were sent."""
        record = self._get(receipt_no)
        hold = record["hold"]
        if hold is None:
            raise ValueError("never held")
        end = core.to_date(hold["解除日"] or on)
        return {"受付番号": receipt_no, "保留日数": (end - core.to_date(hold["返戻保留日"])).days,
                "通知回数": len(record["letters"]), "督促回数": len(hold["督促年月日"]),
                "解除": hold["解除日"] is not None}


# 機能ID: 0270202
def import_online_application(ledger, envelope):
    """取り込み: register an online 認定請求 handed over by 申請管理 (envelope validated against the contract)."""
    shinsei, application, as_of = core.parse_envelope(envelope)
    claim = {"請求年月日": as_of, "申請方法": "オンライン", "household": application["household"]}
    ledger.register_claim(shinsei["受付番号"], claim)
    return shinsei["受付番号"], application, as_of


# 機能ID: 0270202
# 機能ID: 0270203
# 機能ID: 0270204
def process_envelope(envelope, ledger=None):
    """The intake checker. Envelope in; response out: the check result + shinsei_status + jichitai_comment.

    On a defect it registers the 返戻・保留 with the missing document types and prints the notice into the ledger
    (ledger.notices). It never approves: accept means the documents are complete (完了 = formal review passed).
    Returns (response, ledger).
    """
    ledger = ledger if ledger is not None else IntakeLedger()
    receipt_no, application, as_of = import_online_application(ledger, envelope)
    result = check_application(application, as_of)
    response = core.shinsei_response(result, as_of)
    if result["status"] == "hold":
        hold = ledger.register_hold(receipt_no, as_of, "書類不備", result["missing"], as_of)
        ledger.claims[receipt_no]["notices"] = [render_hold_notice(hold), render_hold_info(hold)]
    return response, ledger
