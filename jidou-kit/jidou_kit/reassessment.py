"""2.3 額改定要件審査 (児童手当 v2.0, general): the batch 額改定 for age arrival and birth order.

For a target month, every household is judged twice (the month before and the target month) and the 算定対象 /
支給対象 rows are compared child by child. A household whose 支給額 or per-child 内訳 changes gets one 額改定
record with the reasons (年齢到達, 出生順位変更, 出生, 制度改正, 所得判定). Every number comes from law.json through
`jidou_kit.core`; nothing here is hard-coded.

Each month judgment goes through `revision_explain` (looked up at call time), so the batch always uses exactly
the rule the per-month judgment uses. Synthetic structured JSON in and out; in-memory only, no database, network or
model call. This module never approves, pays or notifies: it lists the revisions a caseworker would confirm.
"""
import copy
from datetime import timedelta

from . import core

REASON_LABELS = {
    "age_reached": "年齢到達",
    "birth_order": "出生順位変更",
    "birth": "出生",
    "law_change": "制度改正",
    "income_status": "所得判定",
}


def _month_first(value):
    """A month as its first day: accepts YYYY-MM-DD (or a date) and YYYY-MM."""
    if isinstance(value, str) and len(value) == 7:
        value = value + "-01"
    return core.month_start(value)


def _previous_first(first):
    return core.month_start(first - timedelta(days=1))


# 機能ID: 0270238
def revision_explain(household, as_of):
    """The 額改定 judgment basis for the month containing as_of: per child rank (oldest first), payable and amount.

    Same shape as `core.explain_month`: {month, regime, income_status, children: [{id, rank, payable, amount}],
    total}. Ages are reckoned the day before the birthday; the month is judged on its first day.
    """
    return core.explain_month(household, as_of)


def _child_reasons(before, after, child, first, regime_changed, income_changed):
    if before is None:
        born = core.to_date(child["birth_date"])
        if core.month_start(born) == _previous_first(first):
            return ["birth"]
        return ["law_change"] if regime_changed else ["birth"]
    if after is None:
        return ["law_change", "age_reached"] if regime_changed else ["age_reached"]
    reasons = []
    if before["rank"] != after["rank"]:
        reasons.append("birth_order")
    if before["payable"] != after["payable"]:
        reasons.append("law_change" if regime_changed else "age_reached")
    if before["amount"] != after["amount"] and not reasons:
        if regime_changed:
            reasons.append("law_change")
        elif income_changed:
            reasons.append("income_status")
        else:
            reasons.append("age_reached")  # age band: 3歳到達, or 小学校修了 before the reform
    return reasons


def _row(r):
    return None if r is None else {"rank": r["rank"], "payable": r["payable"], "amount": r["amount"]}


# 機能ID: 0270238
def revise_household(household, month):
    """The 額改定 record for one household in `month` (vs the month before), or None when no amount changes."""
    first = _month_first(month)
    prev = _previous_first(first)
    before = revision_explain(copy.deepcopy(household), prev.isoformat())
    after = revision_explain(copy.deepcopy(household), first.isoformat())
    regime_changed = before["regime"] != after["regime"]  # the 2024-10 reform also abolished the income limit
    # "none" means no income judgment that month (no payable child, or no limit in force): never a 所得判定 change.
    statuses = (before["income_status"], after["income_status"])
    income_changed = statuses[0] != statuses[1] and "none" not in statuses
    old = {r["id"]: r for r in before["children"]}
    new = {r["id"]: r for r in after["children"]}
    births = {c.get("id"): c for c in household.get("children", [])}
    order = [r["id"] for r in after["children"]] + [i for i in old if i not in new]
    children = []
    for cid in order:
        b, a = old.get(cid), new.get(cid)
        if _row(b) == _row(a):
            continue
        amount_before = b["amount"] if b else 0
        amount_after = a["amount"] if a else 0
        reasons = _child_reasons(b, a, births[cid], first, regime_changed, income_changed)
        children.append({"id": cid, "before": _row(b), "after": _row(a),
                         "amount_before": amount_before, "amount_after": amount_after, "reasons": reasons})
    if before["total"] == after["total"] and all(c["amount_before"] == c["amount_after"] for c in children):
        return None  # a rank-only change with the same amounts is not a 額改定
    reasons = sorted({r for c in children for r in c["reasons"]}, key=list(REASON_LABELS).index)
    if income_changed and not regime_changed and "income_status" not in reasons:
        reasons.append("income_status")
    delta = after["total"] - before["total"]
    return {"household_id": household.get("id"), "month": after["month"], "previous_month": before["month"],
            "regime": after["regime"], "total_before": before["total"], "total_after": after["total"],
            "difference": delta, "direction": "increase" if delta > 0 else "decrease" if delta < 0 else "breakdown",
            "reasons": reasons, "reason_labels": [REASON_LABELS[r] for r in reasons], "children": children}


# 機能ID: 0270238
def batch_revise(households, month):
    """一括額改定: run `revise_household` over every household for `month`; inputs are never modified.

    Returns {month, processed, revised, increase, decrease, revisions: [record]} with records in input order.
    """
    if not isinstance(households, list) or not all(isinstance(h, dict) for h in households):
        raise ValueError("households must be a list of dicts")
    ids = [h.get("id") for h in households]
    if len(set(ids)) != len(ids):
        raise ValueError("household ids must be unique")
    first = _month_first(month)
    revisions = [r for r in (revise_household(h, first.isoformat()) for h in households) if r is not None]
    return {"month": first.strftime("%Y-%m"), "processed": len(households), "revised": len(revisions),
            "increase": sum(r["difference"] > 0 for r in revisions),
            "decrease": sum(r["difference"] < 0 for r in revisions), "revisions": revisions}


# 機能ID: 0270238
def batch_revise_period(households, from_month, to_month):
    """`batch_revise` for every month from `from_month` through `to_month` (inclusive), in order."""
    first, last = _month_first(from_month), _month_first(to_month)
    if last < first:
        raise ValueError("to_month is before from_month")
    out = []
    while first <= last:
        out.append(batch_revise(households, first.isoformat()))
        first = core.month_start(first + timedelta(days=31))
    return out
