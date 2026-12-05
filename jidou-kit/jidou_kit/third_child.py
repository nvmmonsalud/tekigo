"""2.5 第三子加算 (児童手当 v2.0, general): the 確認書 ledger and the batch 額改定 at the age caps.

- 0270410: 「監護相当・生計費の負担についての確認書」 for a 第三子以降算定額算定対象者 (a 兄姉等 past the 児童 cap and
  within the sibling cap): register / update / delete / inquire, with the five 管理項目. Its law-linked entrypoint is
  `required_documents` (the 確認書 is required only from the 2024-10-01 list in law.json, and only for a counted
  older sibling alongside a 児童 in care).
- 0270412: batch 額改定 when a counted 兄姉等 passes the FY end of `third_child_sibling_age_cap` (22).
- 0270413: batch 額改定 when a 児童 passes the FY end of `eligible_child_age_cap` (18).

Every legal number (age caps, dates, document list, amounts) comes from law.json through `jidou_kit.core`.
Synthetic structured JSON only: no names, addresses, My Number or images. Stdlib only, no network, no model.
"""
import copy
from datetime import timedelta

from . import core

# The 管理項目 of 0270410, in the order the requirement lists them.
KAKUNINSHO_FIELDS = (
    "occupation",           # 職業等
    "school",               # 通学先
    "expected_graduation",  # 卒業予定時期 (YYYY-MM)
    "kango_soto",           # 監護相当の状況 (bool)
    "seikeihi_futan",       # 生計費の負担状況 (bool)
)
_BOOL_FIELDS = ("kango_soto", "seikeihi_futan")
KAKUNINSHO = "kakuninsho"


class KakuninshoError(ValueError):
    """A 確認書 operation the rules in force do not allow (unknown record, not an eligible 兄姉等, bad field)."""


def _previous_month_first(first):
    return core.month_start(first - timedelta(days=1))


def _child(household, child_id):
    for child in household.get("children", []):
        if child.get("id") == child_id:
            return child
    raise KakuninshoError("household %s has no child %s" % (household.get("id"), child_id))


def _sibling_cap(on):
    cap = core.law_value_or_none("third_child_sibling_age_cap", on)
    return None if cap is None else cap["counted_until_fy_end_of_age"]


# ---------------------------------------------------------------------------------------------- 0270410
# 機能ID: 0270410
def required_documents(household, as_of):
    """Sorted document types a 認定請求 on as_of must attach; includes the 確認書 for a counted older sibling."""
    return core.required_document_types(household, as_of)


def _check_fields(fields, partial):
    unknown = sorted(set(fields) - set(KAKUNINSHO_FIELDS))
    if unknown:
        raise KakuninshoError("unknown 確認書 fields: %s" % ", ".join(unknown))
    if not partial:
        absent = [f for f in KAKUNINSHO_FIELDS if f not in fields]
        if absent:
            raise KakuninshoError("missing 確認書 fields: %s" % ", ".join(absent))
    for f in _BOOL_FIELDS:
        if f in fields and type(fields[f]) is not bool:
            raise KakuninshoError("%s must be a bool" % f)
    for f in ("occupation", "school"):
        if f in fields and not isinstance(fields[f], str):
            raise KakuninshoError("%s must be a string" % f)
    grad = fields.get("expected_graduation")
    if grad is not None and not (isinstance(grad, str) and len(grad) == 7 and grad[4] == "-"):
        raise KakuninshoError("expected_graduation must be YYYY-MM or null")


def with_kakuninsho(household, ledger, as_of):
    """A copy of household whose 兄姉等 carry `supported` = 監護相当 and 生計費負担 per their 確認書 on file."""
    out = copy.deepcopy(household)
    for child in out.get("children", []):
        record = ledger.records.get((household.get("id"), child.get("id")))
        if record is not None and not core.is_child(child, as_of):
            child["supported"] = record["kango_soto"] and record["seikeihi_futan"]
    return out


class KakuninshoLedger:
    """確認書 records keyed by (household id, child id). A record exists only for an eligible 兄姉等."""

    def __init__(self):
        self.records = {}

    # 機能ID: 0270410
    def eligible(self, household, child_id, as_of):
        """A 第三子以降算定額算定対象者 candidate on as_of: past the 児童 cap, within the sibling cap in force."""
        child = _child(household, child_id)
        cap = _sibling_cap(as_of)
        if cap is None:  # before 2024-10-01 no sibling cap is in force: the 確認書 did not exist
            return False
        on = core.to_date(as_of)
        return (not core.is_child(child, on)) and on <= core.fy_end_of_age(child["birth_date"], cap)

    # 機能ID: 0270410
    def register(self, household, child_id, as_of, fields):
        _check_fields(fields, partial=False)
        key = (household.get("id"), child_id)
        if key in self.records:
            raise KakuninshoError("確認書 already registered for %s/%s" % key)
        if not self.eligible(household, child_id, as_of):
            raise KakuninshoError("%s/%s is not a 兄姉等 in the counted window on %s" % (key + (as_of,)))
        self.records[key] = dict({f: fields[f] for f in KAKUNINSHO_FIELDS}, registered_on=core.to_date(as_of).isoformat())
        return self.inquire(household, child_id, as_of)

    # 機能ID: 0270410
    def update(self, household, child_id, as_of, **fields):
        _check_fields(fields, partial=True)
        record = self._get(household, child_id)
        record.update(fields)
        record["updated_on"] = core.to_date(as_of).isoformat()
        return self.inquire(household, child_id, as_of)

    # 機能ID: 0270410
    def delete(self, household, child_id):
        self._get(household, child_id)
        del self.records[(household.get("id"), child_id)]

    # 機能ID: 0270410
    def inquire(self, household, child_id, as_of):
        """The record, whether it makes the 兄姉等 counted, and whether a 認定請求 on as_of must attach a 確認書."""
        record = dict(self._get(household, child_id))
        applied = with_kakuninsho(household, self, as_of)
        record["supported"] = record["kango_soto"] and record["seikeihi_futan"]
        record["kakuninsho_required"] = KAKUNINSHO in required_documents(applied, as_of)
        return record

    def _get(self, household, child_id):
        key = (household.get("id"), child_id)
        if key not in self.records:
            raise KakuninshoError("no 確認書 for %s/%s" % key)
        return self.records[key]


# ---------------------------------------------------------------------------------------------- 0270412 / 0270413
def _batch(households, month, leaving, breakdown, reason):
    """額改定 rows for every household where a child counted last month is no longer counted (or payable) in month."""
    first = core.month_start(month)
    prev = _previous_month_first(first)
    out = []
    for household in households:
        # ISO strings, not date objects: the entrypoint must take plain JSON arguments.
        before, after = breakdown(household, prev.isoformat()), breakdown(household, first.isoformat())
        rows_before = {r["id"]: r for r in before["children"]}
        rows_after = {r["id"]: r for r in after["children"]}
        changed = []
        for child in household.get("children", []):
            cid = child.get("id")
            if not leaving(child, prev, first):
                continue
            was, now = rows_before.get(cid), rows_after.get(cid)
            if was is None:
                continue
            if now is None or (was["payable"] and not now["payable"]):
                changed.append(cid)
        if changed:
            out.append({"household": household.get("id"), "month": after["month"], "children": sorted(changed),
                        "reason": reason, "before": before["total"], "after": after["total"],
                        "delta": after["total"] - before["total"]})
    return out


# 機能ID: 0270412
def breakdown_at_sibling_cap(household, as_of):
    """Month breakdown (rank, payable, amount per counted child) used by the 22歳 batch."""
    return core.explain_month(household, as_of)


def _past_sibling_cap(child, prev, first):
    cap = _sibling_cap(prev)
    return cap is not None and prev <= core.fy_end_of_age(child["birth_date"], cap) < first


# 機能ID: 0270412
def batch_revise_at_sibling_cap(households, month):
    """額改定 for households whose counted 兄姉等 passed 22歳に達する日以後の最初の3月31日 before `month`."""
    return _batch(households, month, _past_sibling_cap, lambda h, d: breakdown_at_sibling_cap(h, d),
                  "第三子加算: 兄姉等が22歳年度末を経過")


# 機能ID: 0270413
def breakdown_at_child_cap(household, as_of):
    """Month breakdown (rank, payable, amount per counted child) used by the 18歳 batch."""
    return core.explain_month(household, as_of)


def _past_child_cap(child, prev, first):
    cap = core.law_value("eligible_child_age_cap", prev)["child_until_fy_end_of_age"]
    return prev <= core.fy_end_of_age(child["birth_date"], cap) < first


# 機能ID: 0270413
def batch_revise_at_child_cap(households, month):
    """額改定 for households whose 児童 passed 18歳に達する日以後の最初の3月31日 before `month`."""
    return _batch(households, month, _past_child_cap, lambda h, d: breakdown_at_child_cap(h, d),
                  "第三子加算: 児童が18歳年度末を経過")
