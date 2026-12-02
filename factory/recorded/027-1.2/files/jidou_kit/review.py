"""Work item 027-1.2 認定審査 — recorded mock builder output (synthetic data only)."""
from . import core


# 機能ID: 0270211
def register_review(store, result):
    """Register/update/query one 認定審査 result (削除 is `drop`)."""
    store[result["claim_id"]] = {"claim_id": result["claim_id"], "result": result["result"],
                                 "reason": result.get("reason"), "amount": result.get("amount")}
    return store[result["claim_id"]]


# 機能ID: 0270211
def drop_review(store, claim_id):
    return store.pop(claim_id, None)


# 機能ID: 0270213
def missing_tax_info(households):
    return sorted(h["id"] for h in households if not h.get("tax_registered", False))


# 機能ID: 0270214
def assign_cert_number(store, claim_id):
    seq = len(store) + 1
    number = "CERT-{0:06d}".format(seq)
    store[claim_id] = {"claim_id": claim_id, "cert_number": number}
    return number


# 機能ID: 0270215
def manual_cert_number(store, claim_id, number):
    if any(r.get("cert_number") == number for r in store.values()):
        raise ValueError("duplicate cert number: " + number)
    store[claim_id] = {"claim_id": claim_id, "cert_number": number}
    return number


# 機能ID: 0270216
def review_history(store, claim_id):
    return list(store.get(claim_id, {}).get("history", []))


# 機能ID: 0270217
def review(application, as_of):
    """Error check before 認定: incomplete documents block 認定 (same shape as oracle check_application)."""
    return core.hold(application, as_of)


# 機能ID: 0270218
def income_warning(household, as_of):
    """Warning only: the caller decides whether to proceed."""
    from datetime import date
    on = date.fromisoformat(as_of).replace(day=1)
    limit = core.value("income_limit", on)
    if limit is None:
        return {"warning": False, "reason": "no income limit in force"}
    year = on.year - (2 if on.month <= 5 else 1)
    income = household.get("income", {}).get(str(year), 0)
    over = income >= core.threshold(limit, household)
    return {"warning": over, "reason": "income at or above the limit" if over else "under the limit"}
