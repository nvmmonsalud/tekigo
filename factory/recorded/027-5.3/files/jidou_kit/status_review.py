"""Work item 027-5.3 現況審査 — recorded mock builder output (synthetic data only)."""
from . import core


# 機能ID: 0270280
def auto_review(household, as_of):
    """Automatic 現況審査 from synthetic resident/tax/pension flags."""
    return {"household": household.get("id"), "amount": core.amount(household, as_of),
            "changed": bool(household.get("changed", False))}


# 機能ID: 0270281
def changed_list(records):
    return sorted((r for r in records if r.get("changed")), key=lambda r: r.get("id", ""))


# 機能ID: 0270282
def higher_spouse_list(records):
    return sorted((r for r in records if r.get("spouse_income", 0) > r.get("income", 0)),
                  key=lambda r: r.get("id", ""))


# 機能ID: 0270283
def bulk_review(records, as_of):
    return [{"id": r["id"], "amount": core.amount(r["household"], as_of)} for r in records
            if r.get("submitted", True)]


# 機能ID: 0270284
def revoke_over_limit(household, as_of):
    """受給資格消滅: the month's payable amount, 0 once income is at/over the upper limit."""
    return core.amount(household, as_of)
