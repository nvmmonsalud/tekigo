"""1.2 認定審査 (児童手当 v2.0, general; effective-dated v1.1 behaviour retained): review a received 認定請求 and register the 審査結果.

The intake checker (1.1) holds an application with missing documents and never approves. This module is the
only place a claim can be 認定, and only when the review finds no error: input errors, document defects (the
required documents in law.json), children outside the age cap, or a child already approved for another
claimant. Warnings (口座, 市民税データ, 認定開始月, 所得状況) block 認定 until the operator confirms each one.

In-memory ledger only; no database, network or model call. Synthetic structured JSON only (no names, addresses,
My Number or images). Every legal number comes from law.json through `core`.

A review case:
    case = {
      "請求者番号": "SYN000000000001",          # synthetic claimant id
      "請求年月日": "2024-10-15",               # the 認定請求 date (documents are judged on it)
      "請求事由": "出生",
      "認定開始月": "2024-11",                  # YYYY-MM
      "application": {"household": {...}, "submitted": [...]},   # the oracle's application shape
      "口座": {"登録": true, "名義一致": true},   # optional; missing or None = not registered
      "配偶者所得": {"2023": 2000000}            # optional, the spouse's 所得 per year (0270218)
    }
Child ids in households are synthetic and unique across claimants (the duplicate check compares them).
"""
import copy
import re
from datetime import date

from . import core

RESULT_APPROVED = "認定"
RESULT_REJECTED = "却下"
STATUS_REVIEW = "審査中"
STATUS_APPROVED = "認定済"
STATUS_REJECTED = "却下済"
CATEGORIES = ("児童手当", "特例給付")
CASE_REQUIRED = ("請求者番号", "請求年月日", "請求事由", "認定開始月", "application")
CORRECTABLE = ("認定却下事由", "支給区分", "認定年月日", "支給開始年月")
NINTEI_NO_PATTERN = r"[0-9]{7}"
MONTH_PATTERN = r"[0-9]{4}-(0[1-9]|1[0-2])"

E_INPUT = "全般的な入力エラー"
E_DOCUMENT = "書類不備エラー"
E_CHILD_AGE = "児童の年齢エラー"
E_CHILD_DUPLICATE = "児童重複エラー"
W_ACCOUNT = "口座ワーニング"
W_TAX = "市民税データ索引ワーニング"
W_START_MONTH = "認定開始月ワーニング"
W_INCOME = "所得状況ワーニング"


class ReviewError(ValueError):
    """認定 refused: `findings` holds the errors and the unconfirmed warnings."""

    def __init__(self, message, findings):
        super().__init__(message)
        self.findings = findings


def _month_first(month):
    if not isinstance(month, str) or not re.fullmatch(MONTH_PATTERN, month):
        raise ValueError("expected a YYYY-MM month")
    return date(int(month[:4]), int(month[5:7]), 1)


def _next_month(d):
    d = core.to_date(d)
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def income_year(month_first):
    """所得判定の対象年度 for a month (law.json income_limit.income_year): the previous calendar year; for the
    January-May months, the year before that. The same rule `core.income_status` applies."""
    return month_first.year - 2 if month_first.month <= 5 else month_first.year - 1


def _finding(code, message):
    return {"code": code, "message": message}


# ---------------------------------------------------------------------------------------------- 0270217 checks
# 機能ID: 0270217
def review_documents(application, as_of):
    """書類 check at review: the documents a 認定請求 on as_of must attach (law.json required_documents) vs those
    submitted. {"status": "accept" | "hold", "missing": [type]}; a hold is an error that blocks 認定."""
    return core.check_documents(application, as_of)


def _input_errors(case):
    errors = []
    if not isinstance(case, dict):
        return [_finding(E_INPUT, "審査データがありません")]
    for key in CASE_REQUIRED:
        if case.get(key) in (None, "", [], {}):
            errors.append(_finding(E_INPUT, "必須項目 %s が入力されていません" % key))
    for key in ("請求年月日",):
        if case.get(key):
            try:
                core.to_date(case[key])
            except ValueError:
                errors.append(_finding(E_INPUT, "%s の形式が不正です" % key))
    if case.get("認定開始月"):
        try:
            _month_first(case["認定開始月"])
        except ValueError:
            errors.append(_finding(E_INPUT, "認定開始月 の形式が不正です"))
    application = case.get("application")
    if application:
        if not isinstance(application, dict) or not isinstance(application.get("household"), dict):
            errors.append(_finding(E_INPUT, "請求内容（世帯）が入力されていません"))
        elif not application["household"].get("children"):
            errors.append(_finding(E_INPUT, "対象児童が入力されていません"))
    return errors


def _target_children(household, first):
    """対象児童: children in the claimant's care who are 児童 at the first day of the 認定開始月."""
    return [c for c in household.get("children", [])
            if c.get("in_care", True) and core.to_date(c["birth_date"]) < first and core.is_child(c, first)]


def _age_errors(household, first):
    """A registered child who is neither a 児童 nor a counted 兄姉等 at the 認定開始月 is 年齢上支給対象外."""
    errors = []
    for child in household.get("children", []):
        if core.to_date(child["birth_date"]) >= first:
            errors.append(_finding(E_CHILD_AGE, "児童 %s は認定開始月に出生していません" % child.get("id")))
        elif not core.is_child(child, first) and not core.counted_older_sibling(child, first):
            errors.append(_finding(E_CHILD_AGE, "児童 %s は年齢上支給対象外です" % child.get("id")))
    return errors


def _duplicate_errors(household, first, approved_elsewhere):
    errors = []
    for child in _target_children(household, first):
        other = approved_elsewhere.get(child.get("id"))
        if other is not None:
            errors.append(_finding(E_CHILD_DUPLICATE, "児童 %s は他受給者（受付番号 %s）の対象児童として登録済です"
                                   % (child.get("id"), other)))
    return errors


def _tax_warning(household, first):
    if core.law_value_or_none("income_limit", first) is None:
        return []  # no 所得判定 under the rules in force
    year = income_year(first)
    if household.get("income", {}).get(str(year)) is None:
        return [_finding(W_TAX, "所得判定の対象年度（%d年）の税データが存在しません" % year)]
    return []


# 機能ID: 0270218
def income_status_warning(case):
    """所得状況ワーニング: the spouse's 所得 in the 所得判定 year is higher than the claimant's (生計中心者の確認)."""
    first = _month_first(case["認定開始月"])
    year = str(income_year(first))
    claimant = case["application"]["household"].get("income", {}).get(year)
    spouse = (case.get("配偶者所得") or {}).get(year)
    if claimant is None or spouse is None or spouse <= claimant:
        return []
    return [_finding(W_INCOME, "%s年の所得は配偶者（%d）が請求者（%d）より高額です" % (year, spouse, claimant))]


# 機能ID: 0270217
def examine(case, approved_elsewhere=None):
    """審査データのチェック. {"errors": [...], "warnings": [...]}, each {"code", "message"}.

    Errors (認定 impossible): 全般的な入力エラー, 書類不備エラー (law.json required_documents on the 請求年月日),
    児童の年齢エラー (law.json eligible_child_age_cap at the 認定開始月), 児童重複エラー (`approved_elsewhere`:
    child id -> the 受付番号 that already has the child as 対象児童). Warnings: 口座, 市民税データ索引 (only while
    an income limit is in force), 認定開始月 other than the month after the 請求年月日, 所得状況 (0270218).
    """
    errors = _input_errors(case)
    if errors:
        return {"errors": errors, "warnings": []}
    as_of = core.to_date(case["請求年月日"])
    first = _month_first(case["認定開始月"])
    household = case["application"]["household"]
    documents = review_documents(case["application"], as_of.isoformat())
    if documents["status"] != "accept":
        errors.append(_finding(E_DOCUMENT, core.jichitai_comment(documents["missing"], as_of.isoformat())))
    errors += _age_errors(household, first)
    errors += _duplicate_errors(household, first, approved_elsewhere or {})
    warnings = []
    account = case.get("口座")
    if not account or not account.get("登録"):
        warnings.append(_finding(W_ACCOUNT, "口座が登録されていません"))
    elif not account.get("名義一致"):
        warnings.append(_finding(W_ACCOUNT, "口座名義と請求者が異なります"))
    warnings += _tax_warning(household, first)
    if first != _next_month(as_of):
        warnings.append(_finding(W_START_MONTH, "認定開始月（%s）が請求年月日の翌月（%s）ではありません"
                                 % (case["認定開始月"], _next_month(as_of).strftime("%Y-%m"))))
    warnings += income_status_warning(case)
    return {"errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------------------------- the ledger
class ReviewLedger:
    """認定審査情報 keyed by 受付番号: the case, the 審査結果 and its history."""

    def __init__(self):
        self.records = {}
        self.history = []
        self.issued = set()
        self._sequence = 0

    # ------------------------------------------------------------------ cases
    # 機能ID: 0270398
    def open_review(self, receipt_no, case, on):
        """Register a 認定請求 for review (審査状況 審査中)."""
        if receipt_no in self.records:
            raise ValueError("already under review: %s" % receipt_no)
        record = {"受付番号": receipt_no, "case": copy.deepcopy(case), "審査結果": None, "認定却下事由": None,
                  "支給区分": None, "認定年月日": None, "支給開始年月": None, "認定番号": None,
                  "審査状況": STATUS_REVIEW, "findings": None}
        self.records[receipt_no] = record
        self._log(receipt_no, "審査登録", on, None, record)
        return copy.deepcopy(record)

    def _get(self, receipt_no):
        if receipt_no not in self.records:
            raise KeyError(receipt_no)
        return self.records[receipt_no]

    def _approved_elsewhere(self, receipt_no):
        out = {}
        for no, record in self.records.items():
            if no == receipt_no or record["審査結果"] != RESULT_APPROVED:
                continue
            first = _month_first(record["支給開始年月"])
            for child in _target_children(record["case"]["application"]["household"], first):
                out[child.get("id")] = no
        return out

    # 機能ID: 0270217
    def examine(self, receipt_no):
        """Run the 0270217 checks on a case under review; the findings are stored with the record."""
        record = self._get(receipt_no)
        findings = examine(record["case"], self._approved_elsewhere(receipt_no))
        record["findings"] = copy.deepcopy(findings)
        return findings

    # ------------------------------------------------------------------ 審査結果 (0270398, 0270214, 0270215, 0270217)
    # 機能ID: 0270398
    # 機能ID: 0270217
    def decide(self, receipt_no, result, on, reason=None, category=CATEGORIES[0], nintei_no=None, proceed=()):
        """Register the 審査結果.

        却下 needs a 認定却下事由. 認定 runs `examine`: any error refuses it (ReviewError), and each warning must be
        confirmed by its code in `proceed`. 認定 assigns the 認定番号: automatically (0270214) or the manual
        `nintei_no` after a duplicate check (0270215).
        """
        record = self._get(receipt_no)
        if record["審査状況"] != STATUS_REVIEW:
            raise ValueError("審査結果 already registered; correct or delete it first")
        before = copy.deepcopy(record)
        on = core.to_date(on).isoformat()
        if result == RESULT_REJECTED:
            if not reason:
                raise ValueError("却下 needs 認定却下事由")
            record.update({"審査結果": RESULT_REJECTED, "認定却下事由": reason, "認定年月日": on,
                           "審査状況": STATUS_REJECTED})
        elif result == RESULT_APPROVED:
            if category not in CATEGORIES:
                raise ValueError("支給区分 must be one of %s" % (CATEGORIES,))
            findings = self.examine(receipt_no)
            if findings["errors"]:
                raise ReviewError("エラーがあるため認定できません: " +
                                  " / ".join(e["message"] for e in findings["errors"]), findings)
            pending = [w for w in findings["warnings"] if w["code"] not in proceed]
            if pending:
                raise ReviewError("ワーニングの確認が必要です: " + " / ".join(w["message"] for w in pending),
                                  {"errors": [], "warnings": pending})
            number = self.assign_manual_number(nintei_no) if nintei_no is not None else self.assign_number()
            record.update({"審査結果": RESULT_APPROVED, "認定却下事由": None, "支給区分": category,
                           "認定年月日": on, "支給開始年月": record["case"]["認定開始月"], "認定番号": number,
                           "審査状況": STATUS_APPROVED})
        else:
            raise ValueError("審査結果 must be 認定 or 却下")
        self._log(receipt_no, "審査結果登録", on, before, record)
        return copy.deepcopy(record)

    # 機能ID: 0270398
    def correct(self, receipt_no, changes, on, reason):
        """修正 of a registered 審査結果 (not the result itself or the 認定番号; delete and re-decide for those)."""
        record = self._get(receipt_no)
        if record["審査結果"] is None:
            raise ValueError("no 審査結果 to correct")
        if not reason:
            raise ValueError("a correction needs a 修正事由")
        unknown = [k for k in changes if k not in CORRECTABLE]
        if unknown:
            raise ValueError("not correctable: %s" % unknown)
        if "支給区分" in changes and changes["支給区分"] not in CATEGORIES:
            raise ValueError("支給区分 must be one of %s" % (CATEGORIES,))
        if "認定年月日" in changes:
            core.to_date(changes["認定年月日"])
        if "支給開始年月" in changes:
            _month_first(changes["支給開始年月"])
        before = copy.deepcopy(record)
        record.update(copy.deepcopy(changes))
        self._log(receipt_no, "審査結果修正", on, before, record, reason)
        return copy.deepcopy(record)

    # 機能ID: 0270398
    def delete_result(self, receipt_no, on, reason):
        """削除 of the 審査結果: the case returns to 審査中. A deleted 認定番号 is never issued again."""
        record = self._get(receipt_no)
        if record["審査結果"] is None:
            raise ValueError("no 審査結果 to delete")
        if not reason:
            raise ValueError("a deletion needs a 削除事由")
        before = copy.deepcopy(record)
        record.update({k: None for k in ("審査結果", "認定却下事由", "支給区分", "認定年月日", "支給開始年月",
                                         "認定番号")})
        record["審査状況"] = STATUS_REVIEW
        self._log(receipt_no, "審査結果削除", on, before, record, reason)
        return copy.deepcopy(record)

    # 機能ID: 0270398
    def inquire(self, receipt_no):
        """照会: the 管理項目 of one review."""
        record = self._get(receipt_no)
        keys = ("受付番号", "審査結果", "認定却下事由", "支給区分", "認定年月日", "支給開始年月", "認定番号", "審査状況")
        return {k: record[k] for k in keys}

    # 機能ID: 0270400
    def decision_notice(self, receipt_no, issued_on, form="general"):
        """Prepare the selected notice from the current registered review decision."""
        record = self._get(receipt_no)
        result = record["審査結果"]
        if result is None:
            raise ValueError("a notice needs a registered review decision")
        if form not in ("general", "facility"):
            raise ValueError("expected general or facility notice form")
        issued = core.to_date(issued_on)
        if issued < core.to_date(record["認定年月日"]):
            raise ValueError("the issue date precedes the decision")
        title = "児童手当　認定・認定請求却下 通知書"
        if form == "facility":
            title += "（施設等受給者用）"
        fields = [("受付番号", receipt_no), ("発行年月日", issued.isoformat()),
                  ("決定年月日", record["認定年月日"]), ("審査結果", result)]
        if result == RESULT_APPROVED:
            fields.extend((key, record[key]) for key in ("認定番号", "支給区分", "支給開始年月"))
        else:
            fields.append(("認定却下事由", record["認定却下事由"]))
        body = "\n".join([title] + [f"{key}: {value}" for key, value in fields])
        return {"審査結果": result, "発行年月日": issued.isoformat(), "本文": body}

    # 機能ID: 0270024
    def certification_export(self, receipt_no):
        """Build the resident-register record from a recorded approval."""
        record = self._get(receipt_no)
        if record["審査結果"] != RESULT_APPROVED:
            raise ValueError("the resident register requires an approved certification")
        return {"受付番号": receipt_no, "請求者番号": record["case"]["請求者番号"],
                **{k: record[k] for k in ("認定番号", "認定年月日", "支給開始年月", "支給区分")}}

    # ------------------------------------------------------------------ 認定番号 (0270214, 0270215)
    # 機能ID: 0270214
    def assign_number(self):
        """Next free 認定番号 (7 digits), skipping any number already issued (including manual ones)."""
        while True:
            self._sequence += 1
            number = "%07d" % self._sequence
            if not re.fullmatch(NINTEI_NO_PATTERN, number):
                raise ValueError("認定番号 range exhausted")
            if number not in self.issued:
                self.issued.add(number)
                return number

    # 機能ID: 0270215
    def assign_manual_number(self, number):
        """手入力の認定番号: checked for format and for duplicates against every number issued so far."""
        if not isinstance(number, str) or not re.fullmatch(NINTEI_NO_PATTERN, number):
            raise ValueError("認定番号 must be 7 digits")
        if number in self.issued:
            raise ValueError("認定番号 %s is already used" % number)
        self.issued.add(number)
        return number

    # ------------------------------------------------------------------ 税情報 (0270213)
    # 機能ID: 0270213
    def tax_missing(self):
        """対象者の抽出: reviews whose claimant has no 税情報 for the 所得判定 year of the 認定開始月."""
        rows = []
        for no in sorted(self.records):
            case = self.records[no]["case"]
            year = income_year(_month_first(case["認定開始月"]))
            if case["application"]["household"].get("income", {}).get(str(year)) is None:
                rows.append({"受付番号": no, "請求者番号": case["請求者番号"], "対象年": year})
        return rows

    # 機能ID: 0270213
    def register_tax(self, receipt_no, year, income, on):
        """税情報の登録: the claimant's 所得 for a year (未申告 registered later as declared)."""
        if type(year) is not int or type(income) is not int or income < 0:
            raise ValueError("year and income must be integers, income >= 0")
        record = self._get(receipt_no)
        before = copy.deepcopy(record)
        record["case"]["application"]["household"].setdefault("income", {})[str(year)] = income
        self._log(receipt_no, "税情報登録", on, before, record)
        return dict(record["case"]["application"]["household"]["income"])

    # ------------------------------------------------------------------ 履歴 (0270216)
    def _log(self, receipt_no, operation, on, before, after, reason=None):
        self.history.append({"受付番号": receipt_no, "操作": operation, "操作年月日": core.to_date(on).isoformat(),
                             "事由": reason, "before": copy.deepcopy(before), "after": copy.deepcopy(after)})

    # 機能ID: 0270216
    def review_history(self, receipt_no):
        """認定審査情報の履歴: every registration, result, correction, deletion and tax entry, oldest first."""
        self._get(receipt_no)
        return [copy.deepcopy(h) for h in self.history if h["受付番号"] == receipt_no]

    # 機能ID: 0270216
    def state_on(self, receipt_no, on):
        """参照: the 認定審査情報 as it stood at the end of `on` (None before it was registered)."""
        on = core.to_date(on).isoformat()
        state = None
        for h in self.history:
            if h["受付番号"] == receipt_no and h["操作年月日"] <= on:
                state = h["after"]
        return copy.deepcopy(state)
