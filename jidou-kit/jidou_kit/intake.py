"""1.1 認定請求受付 (児童手当 v2.0, general): the intake checker.

Synthetic application in (the 申請管理 envelope), required documents per household, 返戻・保留 with the missing
document types, and no approval while a defect remains: this module has no approval path at all (1.2 認定審査 is
another work item, whose result is only recorded here, never while a defect remains). In-memory ledger only; no
database, network or model call. The 住民基本台帳 link is an injected callable returning synthetic records.
"""
import copy
from datetime import date, timedelta

from . import core

STATUS_CLAIMED = "請求中"
STATUS_REVIEW = "審査中"
STATUS_APPROVED = "認定済み"
STATUS_REJECTED = "却下"
STATUS_HOLD = "認定保留"
STATUS_WITHDRAWN = "取下げ"
# 児童手当法第8条第3項: a claim made within 15 days after the day the reason (birth, move) occurred is treated as made
# on that day. The number is the rule's own name in 機能ID 0270199 (「15日特例」); it is not a law.json parameter.
TOKUREI_DAYS = 15
CLAIM_FIELDS = ("請求年月日", "請求事由", "請求事由年月日", "請求者", "配偶者等", "児童", "年金種別",
                "請求者連絡先", "申請方法", "システム共通コード", "household")
JUKI_LINKED_FIELDS = ("請求者", "配偶者等", "児童")
HOLD_NOTICE_TITLE = "児童手当　関係書類 返戻・保留 通知書"
# 0270393: the 認定請求書 forms and the 住民基本台帳 items that may be printed on them (the city picks a subset).
CLAIM_FORMS = {"general": "児童手当　認定請求書", "facility": "児童手当　認定請求書（施設等受給者用）"}
CLAIM_FORM_ITEMS = ("氏名", "年齢", "生年月日", "住所")
# 0270397: 対象者区分 kept per claim.
SPECIAL_CATEGORIES = {
    "1": "住民基本台帳上で住所を把握できない、法人である未成年後見人",
    "2": "同居父母のうち配偶者と離婚協議中である一般受給者",
    "3": "住民基本台帳上の住所地以外の市町村で受給しているＤＶ避難者",
    "4": "無戸籍児童に係る一般受給者",
    "5": "施設等受給者",
}
FACILITY_CATEGORY = "5"
# 0270365 / 0270368: the 転入・転居予約情報 and 転出証明書情報 items this work keeps. 個人番号 is never among them.
MOVE_KINDS = ("転出証明書情報", "転入予約情報", "転居予約情報")
MOVE_ITEMS = ("番号", "氏名", "生年月日", "性別", "続柄", "世帯主", "従前の住所", "転出先住所", "新住所",
              "異動予定年月日")


def _iso(value):
    return core.to_date(value).isoformat()


def _add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def _age(birth, on):
    """年齢 on `on` under 年齢計算ニ関スル法律 (age n is reached the day before the nth birthday; core.age_reached_on)."""
    birth, on = core.to_date(birth), core.to_date(on)
    if on < birth:
        raise ValueError("birth date is after the date")
    n = on.year - birth.year + 1  # a 1 January birthday reaches the age on 31 December
    while n > 0 and core.age_reached_on(birth, n) > on:
        n -= 1
    return n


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
    lines = [HOLD_NOTICE_TITLE, "",
             "受付番号: %s" % hold["受付番号"], "返戻保留日: %s" % hold["返戻保留日"],
             "返戻保留事由: %s" % hold["返戻保留事由"], "", "次の書類が不足しています。提出してください。"]
    for doc in hold["不備書類種別"]:
        lines.append("・%s（%s）" % (doc["label"], doc["type"]))
    lines.append("")
    lines.append("書類が揃うまで認定は行いません。")
    return "\n".join(lines)


# 機能ID: 0270396
def notice_check(application, as_of):
    """The document check that decides the 返戻・保留 通知書: hold (with the missing types) means a notice is due."""
    return core.check_documents(application, as_of)


# 機能ID: 0270396
def render_hold_notice(hold):
    """「児童手当　関係書類 返戻・保留 通知書」 for one 返戻・保留 record (plain text; no personal data)."""
    return _hold_notice_text(hold)


# 機能ID: 0270203
# 機能ID: 0270396
def issue_hold_notice(ledger, receipt_no, application, as_of):
    """On a document defect: register the 返戻・保留 with the missing types and print the notice. None if complete."""
    result = notice_check(application, as_of)
    if result["status"] != "hold":
        return None
    hold = ledger.register_hold(receipt_no, as_of, "書類不備", result["missing"], as_of)
    notices = [render_hold_notice(hold), render_hold_info(hold)]
    ledger.claims[receipt_no]["notices"] = notices
    return notices[0]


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
        self.moves = []

    # ------------------------------------------------------------------ 請求情報 (0270394)
    # 機能ID: 0270394
    def register_claim(self, receipt_no, claim, juki_linked=False):
        """Register a new 認定請求 (請求中). `juki_linked`: 請求者/配偶者等/児童 come from 住民基本台帳; not edited here."""
        if receipt_no in self.claims:
            raise ValueError("already registered: %s" % receipt_no)
        unknown = [k for k in claim if k not in CLAIM_FIELDS]
        if unknown:
            raise ValueError("unknown claim fields %s" % unknown)
        for key in ("請求年月日", "請求事由年月日"):
            if key in claim:
                _iso(claim[key])
        record = {"受付番号": receipt_no, "claim": copy.deepcopy(claim), "juki_linked": bool(juki_linked),
                  "status": STATUS_CLAIMED, "dates": None, "hold": None, "withdrawal": None, "letters": [],
                  "decision": None, "区分": []}
        self.claims[receipt_no] = record
        return copy.deepcopy(record)

    # 機能ID: 0270394
    def update_claim(self, receipt_no, changes):
        record = self._get(receipt_no)
        unknown = [k for k in changes if k not in CLAIM_FIELDS]
        if unknown:
            raise ValueError("unknown claim fields %s" % unknown)
        if record["juki_linked"] and any(k in JUKI_LINKED_FIELDS for k in changes):
            raise ValueError("住民基本台帳 linked fields are not edited in 児童手当")
        record["claim"].update(copy.deepcopy(changes))
        return copy.deepcopy(record)

    # 機能ID: 0270394
    def delete_claim(self, receipt_no):
        self._get(receipt_no)
        del self.claims[receipt_no]

    # 機能ID: 0270394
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

    # ------------------------------------------------------------------ 審査の状況 (0270395)
    # 機能ID: 0270395
    def start_review(self, receipt_no):
        """請求中 -> 審査中 once the documents are complete (the formal check passed)."""
        record = self._get(receipt_no)
        if record["status"] != STATUS_CLAIMED:
            raise ValueError("%s is %s, not %s" % (receipt_no, record["status"], STATUS_CLAIMED))
        record["status"] = STATUS_REVIEW
        return record["status"]

    # 機能ID: 0270395
    def record_decision(self, receipt_no, decision, on):
        """Record the 1.2 認定審査 result (認定済み / 却下) for the list. Only from 審査中: never while a defect remains."""
        record = self._get(receipt_no)
        if decision not in (STATUS_APPROVED, STATUS_REJECTED):
            raise ValueError("decision must be %s or %s" % (STATUS_APPROVED, STATUS_REJECTED))
        if record["status"] != STATUS_REVIEW:
            raise ValueError("%s is %s; a decision needs %s" % (receipt_no, record["status"], STATUS_REVIEW))
        record["decision"] = {"result": decision, "on": _iso(on)}
        record["status"] = decision
        return copy.deepcopy(record["decision"])

    # 機能ID: 0270395
    def status_list(self, status=None):
        """審査の状況 per 請求者 (請求中 / 審査中 / 認定済み / 認定保留 / 却下 / 取下げ), optionally one status only."""
        rows = []
        for no in sorted(self.claims):
            record = self.claims[no]
            if status is None or record["status"] == status:
                rows.append({"受付番号": no, "請求年月日": record["claim"].get("請求年月日", ""),
                             "status": record["status"]})
        return rows

    # 機能ID: 0270395
    def render_status_list(self, status=None):
        """「審査状況一覧」 output (CSV text; synthetic ids only)."""
        rows = ["受付番号,請求年月日,審査状況"]
        rows += [",".join([r["受付番号"], r["請求年月日"], r["status"]]) for r in self.status_list(status)]
        return "\n".join(rows)

    # 機能ID: 0270205
    def hold_list(self):
        """「返戻・保留対象者一覧」 (児童手当): every claim currently 認定保留, with its outstanding 不備書類種別."""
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

    # ------------------------------------------------------------------ 対象者区分 (0270397)
    # 機能ID: 0270397
    def set_category(self, receipt_no, code, on):
        """Register one 対象者区分 (SPECIAL_CATEGORIES code) on a claim; registering it twice is an error."""
        record = self._get(receipt_no)
        if code not in SPECIAL_CATEGORIES:
            raise ValueError("unknown 対象者区分 %r" % (code,))
        if any(c["区分"] == code for c in record["区分"]):
            raise ValueError("%s already has 対象者区分 %s" % (receipt_no, code))
        record["区分"].append({"区分": code, "名称": SPECIAL_CATEGORIES[code], "登録日": _iso(on)})
        record["区分"].sort(key=lambda c: c["区分"])
        return copy.deepcopy(record["区分"])

    # 機能ID: 0270397
    def clear_category(self, receipt_no, code):
        record = self._get(receipt_no)
        kept = [c for c in record["区分"] if c["区分"] != code]
        if len(kept) == len(record["区分"]):
            raise ValueError("%s has no 対象者区分 %s" % (receipt_no, code))
        record["区分"] = kept
        return copy.deepcopy(kept)

    # 機能ID: 0270397
    def claims_in_category(self, code):
        """受付番号 of every claim managed under 対象者区分 `code`."""
        if code not in SPECIAL_CATEGORIES:
            raise ValueError("unknown 対象者区分 %r" % (code,))
        return [no for no in sorted(self.claims) if any(c["区分"] == code for c in self.claims[no]["区分"])]

    # ------------------------------------------------------------------ 認定請求書 (0270393)
    # 機能ID: 0270393
    def render_claim_form(self, receipt_no, juki_record, on, print_items=CLAIM_FORM_ITEMS):
        """「児童手当　認定請求書」 (施設等受給者用 when the claim has 対象者区分 5), pre-printed from 住民基本台帳.

        juki_record: the claimant's 住民基本台帳 record (synthetic) with 氏名, 生年月日 and 住所. print_items: the city's
        parameter, a subset of CLAIM_FORM_ITEMS in print order. 年齢 is computed on `on`; 個人番号 is never printed.
        """
        record = self._get(receipt_no)
        if not print_items or any(i not in CLAIM_FORM_ITEMS for i in print_items) or \
                len(set(print_items)) != len(print_items):
            raise ValueError("print_items must be distinct items of %s" % (CLAIM_FORM_ITEMS,))
        facility = any(c["区分"] == FACILITY_CATEGORY for c in record["区分"])
        values = {"氏名": juki_record["氏名"], "生年月日": _iso(juki_record["生年月日"]),
                  "住所": juki_record["住所"], "年齢": "%d歳" % _age(juki_record["生年月日"], on)}
        lines = [CLAIM_FORMS["facility" if facility else "general"], "受付番号: %s" % receipt_no]
        lines += ["%s: %s" % (item, values[item]) for item in print_items]
        return "\n".join(lines)

    # ------------------------------------------------------------------ 転入・転居予約 / 転出証明書情報 (0270365, 0270368)
    def _store_move(self, kind, key, record, on):
        if kind not in MOVE_KINDS:
            raise ValueError("unknown kind %r" % (kind,))
        if not isinstance(record, dict):
            raise ValueError("no %s for %s in 住民基本台帳" % (kind, key))
        if any(m["種別"] == kind and m["key"] == key for m in self.moves):
            raise ValueError("%s %s already fetched" % (kind, key))
        row = {"種別": kind, "key": key, "取得日": _iso(on)}
        row.update({item: record[item] for item in MOVE_ITEMS if item in record})  # 個人番号 is never kept
        self.moves.append(row)
        return copy.deepcopy(row)

    # 機能ID: 0270365
    def fetch_tenshutsu(self, juki, key, on, moved_in_on=None):
        """転入前: fetch the 転出証明書情報 for `key` from 住民基本台帳 (`juki(kind, key)` -> record or None).

        Keeps only the items 児童手当 uses (MOVE_ITEMS); 個人番号 and every other item are dropped. Refused once the
        転入 is done (`moved_in_on` on or before `on`).
        """
        if moved_in_on is not None and core.to_date(moved_in_on) <= core.to_date(on):
            raise ValueError("転出証明書情報 is fetched before the 転入, not after")
        return self._store_move("転出証明書情報", key, juki("転出証明書情報", key), on)

    # 機能ID: 0270368
    def fetch_reservation(self, juki, kind, key, on):
        """Fetch a 転入予約情報 or 転居予約情報 from 住民基本台帳 (same item rule as fetch_tenshutsu)."""
        if kind not in ("転入予約情報", "転居予約情報"):
            raise ValueError("kind must be 転入予約情報 or 転居予約情報")
        return self._store_move(kind, key, juki(kind, key), on)

    # 機能ID: 0270368
    def search_moves(self, **criteria):
        """Search 転入予約情報 / 転居予約情報 / 転出証明書情報 by their data items (exact match on every criterion).

        Criteria are MOVE_ITEMS plus 種別 and 取得日; 異動予定年月日 also accepts a (from, to) range. Screen output.
        """
        allowed = set(MOVE_ITEMS) | {"種別", "取得日"}
        unknown = sorted(set(criteria) - allowed)
        if unknown:
            raise ValueError("unknown search items %s" % unknown)
        out = []
        for row in self.moves:
            ok = True
            for item, wanted in criteria.items():
                if item == "異動予定年月日" and isinstance(wanted, (tuple, list)):
                    value = row.get(item)
                    ok = value is not None and _iso(wanted[0]) <= _iso(value) <= _iso(wanted[1])
                else:
                    ok = row.get(item) == wanted
                if not ok:
                    break
            if ok:
                out.append(copy.deepcopy(row))
        return sorted(out, key=lambda r: (r["種別"], r["key"]))

    # 機能ID: 0270368
    def render_moves(self, rows):
        """帳票 output of search_moves rows (CSV text)."""
        header = ("種別", "key", "取得日") + MOVE_ITEMS
        lines = [",".join(header)]
        lines += [",".join(str(r.get(h, "")) for h in header) for r in rows]
        return "\n".join(lines)


# 機能ID: 0270202
def import_online_application(ledger, envelope):
    """Read a validated online claim. A supplied ledger also registers it for the standalone import operation."""
    shinsei, application, as_of = core.parse_envelope(envelope)
    receipt_no = shinsei["受付番号"]
    if ledger is not None:
        _register_online_claim(ledger, receipt_no, application, as_of)
    return receipt_no, application, as_of


def _register_online_claim(ledger, receipt_no, application, as_of):
    claim = {"請求年月日": as_of, "申請方法": "オンライン", "household": application["household"]}
    ledger.register_claim(receipt_no, claim)


# 機能ID: 0270202
# 機能ID: 0270203
# 機能ID: 0270396
def process_envelope(envelope, ledger=None):
    """The intake checker. Envelope in; response out: the check result + shinsei_status + jichitai_comment.

    On a defect it registers the 返戻・保留 with the missing document types and prints the notice into the ledger
    (ledger.notices). It never approves: accept means the documents are complete (完了 = formal review passed).
    Returns (response, ledger).
    """
    ledger = ledger if ledger is not None else IntakeLedger()
    receipt_no, application, as_of = import_online_application(None, envelope)
    response = core.shinsei_response(check_application(application, as_of), as_of)
    _register_online_claim(ledger, receipt_no, application, as_of)
    if envelope["shinsei"].get("宛名番号"):
        ledger.claims[receipt_no]["addressee"] = envelope["shinsei"]["宛名番号"]
    if issue_hold_notice(ledger, receipt_no, application, as_of) is None:
        ledger.start_review(receipt_no)
    return response, ledger
