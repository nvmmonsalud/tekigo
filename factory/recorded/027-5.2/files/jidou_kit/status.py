"""Work item 027-5.2 現況届受付 — recorded mock builder output (synthetic data only)."""
from . import core


# 機能ID: 0270273
def register_status(store, record):
    store[record["id"]] = {"id": record["id"], "received_on": record["received_on"],
                           "household": record.get("household"), "status": "受付"}
    return store[record["id"]]


# 機能ID: 0270274
def import_punch(records, rows):
    """Import punch/barcode rows; duplicate ids are refused."""
    seen = {r["id"] for r in records}
    out = list(records)
    for row in rows:
        if row["id"] in seen:
            raise ValueError("duplicate id: " + row["id"])
        seen.add(row["id"])
        out.append({"id": row["id"], "received_on": row["received_on"], "status": "取込"})
    return out


# 機能ID: 0270275
def ingest_online_status(payload):
    return {"id": payload["id"], "received_on": payload["received_on"], "status": "取込",
            "household": payload.get("household")}


# 機能ID: 0270276
def warn_not_required(record):
    return {"warning": not record.get("status_required", True),
            "record": {**record, "status": "要確認" if not record.get("status_required", True) else record.get("status")}}


# 機能ID: 0270277
def amend_status(store, record_id, changes):
    record = store[record_id]
    record.update(changes)
    return record


# 機能ID: 0270278
def check_import(rows):
    errors = []
    seen = set()
    for row in rows:
        if row["id"] in seen:
            errors.append({"id": row["id"], "error": "duplicate"})
        seen.add(row["id"])
        if not row.get("received_on"):
            errors.append({"id": row["id"], "error": "missing received_on"})
    return errors


# 機能ID: 0270279
def error_list(rows):
    return {"title": "現況届取込エラーリスト", "errors": check_import(rows)}
