"""Tiny synthetic intake checker. Deliberate violations make the demo fail.

Law behavior delegates to TK-2 here; this is an adapter demonstration, not an
independent implementation or a production municipal system.
"""
from oracle.jidouteate import ORACLE


# 機能ID: 0270201
def amount(household, as_of):
    return ORACLE.monthly_amount(household, as_of)


# 機能ID: 0270203
def hold(application, as_of):
    return ORACLE.check_application(application, as_of)


# 機能ID: 0270217
def review(application, as_of):
    return ORACLE.check_application(application, as_of)


# 機能ID: 0270410
def documents(household, as_of):
    return ORACLE.required_documents(household, as_of)


# 機能ID: 0270205
def hold_list(records):
    return [r for r in records if r["status"] == "hold"]


# 機能ID: 0270206
def missing_notice(record):
    return {"missing": list(record["missing"])}


# 機能ID: 0270208
def reminder_count(record):
    return len(record.get("reminders", []))


# 機能ID: 0270063
def bank_export_handler(account):
    """Intentionally forbidden for the general municipality demo."""
    return {"exported": account}


ROUTES = {"/holds": hold_list, "/notice": missing_notice, "/bank-export": bank_export_handler}
