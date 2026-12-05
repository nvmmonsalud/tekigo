"""5.3 現況審査 (児童手当 v2.0, general): review and update of current recipients, and 受給資格消滅.

v2.0 drops 区分変更 from the review (it moved to a separate ID that is na for general): a review updates the
recipient's household and 支給要件 (支給対象児童数, 所得要件) and the 月額; it never changes 支給区分 or 被用者区分.

Synthetic structured JSON only: no names, addresses, My Number or images. In-memory ledger only; no database,
network or model call. Every legal number comes from law.json through `jidou_kit.core`.

A recipient record (受給者) is:
    {"受給者番号": "SYN000000000001",
     "現況届": "要" | "不要",            # whether this recipient must submit a 現況届
     "household": <the oracle household shape>, plus optionally
         "spouse": {"income": {"2023": 4000000}, "dependents": 0, "elderly_dependents": 0}}

The household stands in for the linked sources: `children` (birth, 監護) is the 住民基本台帳, `income` the 税情報 and
`claimant.employee` the 年金情報 (厚生年金 加入 = 被用者). Review inputs patch those parts before judging.
"""
import copy

from . import core

STATUS_ACTIVE = "受給中"
STATUS_EXTINGUISHED = "消滅"
TODOKE_REQUIRED = "要"
TODOKE_NOT_REQUIRED = "不要"
SHOTOKU_OK = "適合"
SHOTOKU_OVER = "所得上限超過"
# 支給要件 (who is payable): 支給対象児童数 and the 所得要件 against the 所得上限限度額 (always 適合 from 2024-10-01,
# when law.json has no income limit). A change in either is listed in 支給要件変更対象者一覧.
REQUIREMENTS = ("支給対象児童数", "所得要件")
PERSONS = ("受給者", "配偶者")


# 機能ID: 0270284
def review_month(household, as_of):
    """The 現況審査 judgment of one month: per-child 支給対象 / amount and the income status against both limits."""
    return core.explain_month(household, as_of)


def _person_household(household, person):
    """The household judged on one person's income (受給者: as given; 配偶者: the spouse's income and 扶養)."""
    if person == "受給者":
        return household
    spouse = household.get("spouse")
    if not isinstance(spouse, dict) or not isinstance(spouse.get("income"), dict):
        return None
    out = {k: v for k, v in household.items() if k != "spouse"}
    out["income"] = spouse["income"]
    out["dependents"] = int(spouse.get("dependents", 0))
    out["elderly_dependents"] = int(spouse.get("elderly_dependents", 0))
    return out


# 機能ID: 0270284
def over_limit_persons(household, as_of):
    """Which of 受給者 / 配偶者 has income at or above the 所得上限限度額 in force for the month containing as_of."""
    as_of = core.to_date(as_of).isoformat()
    out = []
    for person in PERSONS:
        judged = _person_household(household, person)
        if judged is not None and review_month(judged, as_of)["income_status"] == "over":
            out.append(person)
    return out


def _requirements(explained):
    """支給要件 and 月額 from one month's judgment (no 区分: v2.0 reviews update, they do not change 区分)."""
    return {"支給対象児童数": sum(1 for r in explained["children"] if r["payable"]),
            "所得要件": SHOTOKU_OVER if explained["income_status"] == "over" else SHOTOKU_OK,
            "月額": explained["total"]}


def income_year(as_of):
    """The income year judged for the month containing as_of (law.json income_limit.income_year: Jan-May, two back)."""
    first = core.month_start(as_of)
    return first.year - 2 if first.month <= 5 else first.year - 1


def _check_rid(rid):
    if not isinstance(rid, str) or not rid:
        raise ValueError("受給者番号 must be a non-empty string")


def _patch(household, juki=None, tax=None, pension=None, todoke=None):
    """A copy of the household with 住民基本台帳 (children), 税 (income by year), 年金 (employee) and 現況届 applied."""
    h = copy.deepcopy(household)
    if juki is not None:
        if not isinstance(juki, list) or not all(isinstance(c, dict) and "birth_date" in c for c in juki):
            raise ValueError("住民基本台帳 must be a list of children with birth_date")
        h["children"] = copy.deepcopy(juki)
    if tax is not None:
        if not isinstance(tax, dict) or not all(type(v) is int and v >= 0 for v in tax.values()):
            raise ValueError("税情報 must map a year to a non-negative int income")
        h["income"] = dict(h.get("income", {}), **tax)
    if pension is not None:
        if type(pension.get("employee") if isinstance(pension, dict) else None) is not bool:
            raise ValueError("年金情報 must give employee as a bool")
        h["claimant"] = dict(h["claimant"], employee=pension["employee"])
    if todoke is not None:
        if not isinstance(todoke, dict):
            raise ValueError("現況届 must be a dict")
        if "employee" in todoke:
            if type(todoke["employee"]) is not bool:
                raise ValueError("現況届.employee must be a bool")
            h["claimant"] = dict(h["claimant"], employee=todoke["employee"])
        by_id = {c.get("id"): c for c in h.get("children", [])}
        for row in todoke.get("children", []):
            child = by_id.get(row.get("id")) if isinstance(row, dict) else None
            if child is None:
                raise ValueError("現況届 names a child not in 住民基本台帳: %r" % (row,))
            for flag in ("in_care", "supported"):
                if flag in row:
                    if type(row[flag]) is not bool:
                        raise ValueError("現況届.children.%s must be a bool" % flag)
                    child[flag] = row[flag]
    return h


class StatusReviewLedger:
    """受給者 keyed by 受給者番号, the 支給要件 each review set, the change log and the 消滅 records."""

    def __init__(self, recipients=()):
        self.recipients = {}
        self.changes = []
        for record in recipients:
            self.add_recipient(record)

    def add_recipient(self, record):
        rid = record.get("受給者番号") if isinstance(record, dict) else None
        _check_rid(rid)
        if rid in self.recipients:
            raise ValueError("already registered: %s" % rid)
        if record.get("現況届") not in (TODOKE_REQUIRED, TODOKE_NOT_REQUIRED):
            raise ValueError("現況届 must be 要 or 不要")
        if not isinstance(record.get("household"), dict):
            raise ValueError("household must be a dict")
        rec = {"受給者番号": rid, "現況届": record["現況届"], "household": copy.deepcopy(record["household"]),
               "status": STATUS_ACTIVE, "審査日": None, "審査方法": None}
        for key in REQUIREMENTS + ("月額",):
            rec[key] = record.get(key)
        self.recipients[rid] = rec
        return copy.deepcopy(rec)

    def get(self, rid):
        return copy.deepcopy(self.recipients[rid])

    def _targets(self, ids, todoke):
        """一括 (ids None: every active recipient of that 現況届 class) or 個別 (the listed ones, validated)."""
        if ids is None:
            return [rid for rid, r in sorted(self.recipients.items())
                    if r["現況届"] == todoke and r["status"] == STATUS_ACTIVE]
        out = []
        for rid in ids:
            rec = self.recipients.get(rid)
            if rec is None:
                raise ValueError("unknown 受給者番号 %r" % (rid,))
            if rec["現況届"] != todoke:
                raise ValueError("%s: 現況届 is %s, not %s" % (rid, rec["現況届"], todoke))
            if rec["status"] != STATUS_ACTIVE:
                raise ValueError("%s: not an active recipient" % rid)
            out.append(rid)
        return out

    def _apply(self, rid, household, as_of, method):
        """Store the reviewed household, 支給要件 and 月額 (更新); log a change when a 支給要件 moved."""
        rec = self.recipients[rid]
        after = _requirements(review_month(household, as_of))
        before = {k: rec[k] for k in REQUIREMENTS + ("月額",)}
        changed = [k for k in REQUIREMENTS if before[k] != after[k]]
        same_day_changes = rec.get("直近審査変更項目", []) if rec.get("審査日") == as_of else []
        rec.update(after, household=household, 審査日=as_of, 審査方法=method)
        row = {"受給者番号": rid, "審査日": as_of, "審査方法": method, "変更項目": changed,
               "変更前": before, "変更後": dict(after)}
        rec["直近審査変更項目"] = sorted(set(changed) | set(same_day_changes))
        if changed:
            self.changes.append(copy.deepcopy(row))
        return row

    # 機能ID: 0270432
    def auto_review(self, as_of, ids=None, juki=None, tax=None, pension=None):
        """現況届提出不要者: review from 住民基本台帳 / 税 / 年金 情報 and update, 一括 (ids None) or 個別.

        juki / tax / pension map 受給者番号 to the latest children list, {year: income} and {"employee": bool}.
        """
        as_of = core.to_date(as_of).isoformat()
        juki, tax, pension = juki or {}, tax or {}, pension or {}
        targets = self._targets(ids, TODOKE_NOT_REQUIRED)
        stray = [rid for rid in sorted(set(juki) | set(tax) | set(pension)) if rid not in targets]
        if stray:
            raise ValueError("source data for recipients outside this review: %s" % stray)
        reviewed = {rid: _patch(self.recipients[rid]["household"], juki.get(rid), tax.get(rid), pension.get(rid))
                    for rid in targets}
        for rid, household in reviewed.items():
            review_month(household, as_of)  # judge every target before updating any (OutOfDomain, missing income)
        return [self._apply(rid, household, as_of, "自動審査") for rid, household in reviewed.items()]

    # 機能ID: 0270434
    def review_submitted(self, as_of, submissions, juki=None, tax=None):
        """現況届提出者: review the submitted 現況届 with 住民基本台帳 / 税 情報 and update in one batch.

        submissions maps 受給者番号 to the 現況届: {"提出日", "employee"?, "children": [{"id", "in_care"?, "supported"?}]}.
        Returns {"reviewed": [rows], "未提出": [受給者番号 of 要-recipients with no 現況届]}.
        """
        as_of = core.to_date(as_of).isoformat()
        if not isinstance(submissions, dict):
            raise ValueError("submissions must map 受給者番号 to a 現況届")
        juki, tax = juki or {}, tax or {}
        targets = self._targets(sorted(submissions), TODOKE_REQUIRED)
        stray = [rid for rid in sorted(set(juki) | set(tax)) if rid not in submissions]
        if stray:
            raise ValueError("source data for recipients without a 現況届: %s" % stray)
        reviewed = {}
        for rid in targets:
            todoke = submissions[rid]
            if not isinstance(todoke, dict) or "提出日" not in todoke:
                raise ValueError("%s: 現況届 needs 提出日" % rid)
            core.to_date(todoke["提出日"])
            reviewed[rid] = _patch(self.recipients[rid]["household"], juki.get(rid), tax.get(rid), None, todoke)
            review_month(reviewed[rid], as_of)
        rows = [self._apply(rid, household, as_of, "現況届審査") for rid, household in reviewed.items()]
        missing = [rid for rid in self._targets(None, TODOKE_REQUIRED) if rid not in submissions]
        return {"reviewed": rows, "未提出": missing}

    # 機能ID: 0270433
    def change_list(self, since=None, until=None):
        """支給要件変更対象者一覧: one row per 支給要件 change, optionally within [since, until] by 審査日."""
        lo = core.to_date(since).isoformat() if since is not None else ""
        hi = core.to_date(until).isoformat() if until is not None else "9999-12-31"
        return [copy.deepcopy(c) for c in self.changes if lo <= c["審査日"] <= hi]

    # 機能ID: 0270433
    def render_change_list(self, since=None, until=None):
        """The 帳票 「支給要件変更対象者一覧」 as CSV text (no personal data: 受給者番号 only)."""
        lines = ["支給要件変更対象者一覧",
                 "受給者番号,審査日,審査方法,変更項目,変更前支給対象児童数,変更後支給対象児童数,"
                 "変更前所得要件,変更後所得要件,変更前月額,変更後月額"]
        for c in self.change_list(since, until):
            b, a = c["変更前"], c["変更後"]
            cells = [c["受給者番号"], c["審査日"], c["審査方法"], "/".join(c["変更項目"]),
                     b["支給対象児童数"], a["支給対象児童数"], b["所得要件"], a["所得要件"], b["月額"], a["月額"]]
            lines.append(",".join("" if v is None else str(v) for v in cells))
        return "\n".join(lines) + "\n"

    # 機能ID: 0270282
    def spouse_higher_income_list(self, as_of):
        """Recipients whose 配偶者 has a higher income than the 受給者 in the income year judged for as_of."""
        year = str(income_year(as_of))
        rows = []
        for rid, rec in sorted(self.recipients.items()):
            if rec["status"] != STATUS_ACTIVE:
                continue
            household = rec["household"]
            spouse = household.get("spouse")
            mine = household.get("income", {}).get(year)
            theirs = spouse.get("income", {}).get(year) if isinstance(spouse, dict) else None
            if mine is None or theirs is None:
                continue
            if theirs > mine:
                rows.append({"受給者番号": rid, "所得年": year, "受給者所得": mine, "配偶者所得": theirs})
        return rows

    # 機能ID: 0270282
    def render_spouse_higher_income_list(self, as_of):
        lines = ["配偶者高所得対象者一覧", "受給者番号,所得年,受給者所得,配偶者所得"]
        for r in self.spouse_higher_income_list(as_of):
            lines.append("%s,%s,%d,%d" % (r["受給者番号"], r["所得年"], r["受給者所得"], r["配偶者所得"]))
        return "\n".join(lines) + "\n"

    # 機能ID: 0270284
    def extinguish_over_limit(self, as_of, ids=None):
        """受給資格消滅: recipients whose 受給者 or 配偶者 income is at or above the 所得上限限度額 after 現況審査.

        ids None processes every active recipient (一括); a list processes those only (個別). Returns the 消滅 rows.
        """
        as_of = core.to_date(as_of).isoformat()
        if ids is None:
            targets = [rid for rid, r in sorted(self.recipients.items()) if r["status"] == STATUS_ACTIVE]
        else:
            targets = list(ids)
            for rid in targets:
                if self.recipients.get(rid, {}).get("status") != STATUS_ACTIVE:
                    raise ValueError("%r: not an active recipient" % (rid,))
        judged = {rid: over_limit_persons(self.recipients[rid]["household"], as_of) for rid in targets}
        out = []
        for rid in targets:
            if not judged[rid]:
                continue
            rec = self.recipients[rid]
            before = {k: rec[k] for k in REQUIREMENTS + ("月額",)}
            rec.update(status=STATUS_EXTINGUISHED, 消滅日=as_of, 消滅事由="所得上限限度額超過",
                       消滅対象者=list(judged[rid]), 所得要件=SHOTOKU_OVER, 月額=0)
            after = {k: rec[k] for k in REQUIREMENTS + ("月額",)}
            row = {"受給者番号": rid, "消滅日": as_of, "消滅事由": "所得上限限度額超過", "対象者": list(judged[rid])}
            self.changes.append({"受給者番号": rid, "審査日": as_of, "審査方法": "受給資格消滅",
                                 "変更項目": ["受給資格"] + [k for k in REQUIREMENTS if before[k] != after[k]],
                                 "変更前": before, "変更後": after})
            out.append(row)
        return out
