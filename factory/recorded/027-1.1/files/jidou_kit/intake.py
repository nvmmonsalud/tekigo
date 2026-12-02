"""Work item 027-1.1 認定請求受付 — recorded mock builder output (synthetic data only).

Generated for the offline replay fallback (factory/recorded). Every function is a small synthetic stand-in that
makes the citation and test contract real; it is not a production intake checker and holds no real PII.
"""
from . import core


# 機能ID: 0270195
def export_claim_form(household, as_of):
    """Synthetic 認定請求書 fields, one row per child id."""
    return {"form": "児童手当・特例給付 認定請求書", "as_of": as_of,
            "children": sorted(c["id"] for c in household.get("children", []))}


# 機能ID: 0270196
def register_claim(store, claim):
    """Insert or replace a claim record in the in-memory store; returns the stored record."""
    record = {"id": claim["id"], "claimant": claim.get("claimant"), "status": "受付",
              "incident_date": claim.get("incident_date"), "submitted_date": claim.get("submitted_date")}
    store[record["id"]] = record
    return record


# 機能ID: 0270197
def list_claimants(store):
    return sorted(({"id": r["id"], "claimant": r.get("claimant")} for r in store.values()),
                  key=lambda r: r["id"])


# 機能ID: 0270198
def claim_statuses(store):
    return sorted(({"id": r["id"], "status": r["status"]} for r in store.values()), key=lambda r: r["id"])


# 機能ID: 0270199
def special_15day(claim):
    """15日特例: the incident and the application date are within 15 days."""
    from datetime import date
    incident = date.fromisoformat(claim["incident_date"])
    submitted = date.fromisoformat(claim["submitted_date"])
    return abs((submitted - incident).days) <= 15


# 機能ID: 0270200
def backdate_claim(claim, incident_date, submitted_date):
    """Register an incident/submission date pair that may lie in the past."""
    from datetime import date
    if date.fromisoformat(submitted_date) < date.fromisoformat(incident_date):
        raise ValueError("submitted_date precedes incident_date")
    return {**claim, "incident_date": incident_date, "submitted_date": submitted_date}


# 機能ID: 0270201
def amount(household, as_of):
    """Monthly 児童手当 for the month containing as_of (same shape as oracle monthly_amount)."""
    return core.amount(household, as_of)


# 機能ID: 0270202
def ingest_online(payload):
    """Normalise a synthetic online application into the intake envelope shape."""
    return {"household": payload["household"],
            "submitted": sorted(payload.get("documents", []))}


# 機能ID: 0270203
def hold(application, as_of):
    """返戻・保留: hold when a required document is missing (same shape as oracle check_application)."""
    return core.hold(application, as_of)


# 機能ID: 0270204
def hold_notice(record):
    return {"notice": "児童手当・特例給付 関係書類 返戻・保留 通知書",
            "missing": sorted(record.get("missing", []))}


# 機能ID: 0270205
def hold_list(records):
    return [r for r in records if r["status"] == "hold"]


# 機能ID: 0270206
def missing_notice(record):
    return {"title": "不足書類等の提出について", "missing": list(record["missing"])}


# 機能ID: 0270207
def repeat_notice(record):
    """Repeat the missing-document notice; the caller may do this any number of times."""
    out = {**record, "reminders": list(record.get("reminders", [])) + ["不足書類等の提出について"]}
    return out


# 機能ID: 0270208
def reminder_count(record):
    return len(record.get("reminders", []))


# 機能ID: 0270209
def hold_info(record):
    return {"hold_date": record.get("hold_date"), "reason": record.get("reason"),
            "missing": sorted(record.get("missing", [])), "submitted": record.get("submitted", False)}


# 機能ID: 0270210
def withdraw_claim(store, claim_id, reason):
    record = store[claim_id]
    record.update({"status": "取下げ", "withdraw_reason": reason})
    return record


# 機能ID: 0270365
def transfer_out_info(record):
    return {k: record.get(k) for k in ("transfer_out_no", "previous_city", "moved_on")}


# 機能ID: 0270368
def search_transfer(records, field, value):
    return sorted((r for r in records if r.get(field) == value), key=lambda r: r.get("id", ""))


# 機能ID: 0270369
def print_transfer_section(record):
    return "転入届: {id} / 転出証明書: {no}".format(id=record.get("id"), no=record.get("transfer_out_no"))


# 機能ID: 0270370
def accept_cancel(record, receipt_no):
    return {**record, "status": "cancel_accepted", "receipt_no": receipt_no}
