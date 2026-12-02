"""Shared arithmetic for the recorded mock builder output (synthetic data only).

This is the same implementation as `examples/toy-sut/intake.py` (the committed toy), split into helpers so each
work item's module can cite only its own 機能ID. It reads `law.json`, an exact snapshot of the law parameters
cited in `params/jidouteate_law.json`; no oracle module is imported. This file is a mock builder artifact for the
offline replay fallback, not a product build and not a legal authority.
"""
import json
from datetime import date, timedelta
from pathlib import Path

LAW = json.loads(Path(__file__).with_name("law.json").read_text(encoding="utf-8"))


def value(name, on):
    entries = [e for e in LAW[name] if e["effective_from"] <= on.isoformat()]
    if not entries:
        raise ValueError("unverified date for " + name)
    return entries[-1]["value"]


def fiscal_end(birth, years):
    b = date.fromisoformat(birth)
    try:
        reached = b.replace(year=b.year + years) - timedelta(days=1)
    except ValueError:
        reached = date(b.year + years, 2, 28)
    march = date(reached.year, 3, 31)
    return march if reached <= march else march.replace(year=march.year + 1)


def under_three(birth, on):
    b = date.fromisoformat(birth)
    try:
        reached = b.replace(year=b.year + 3) - timedelta(days=1)
    except ValueError:
        reached = date(b.year + 3, 2, 28)
    return on <= reached


def child(c, on):
    return on <= fiscal_end(c["birth_date"], value("eligible_child_age_cap", on)["child_until_fy_end_of_age"])


def older(c, on):
    rule = value("third_child_sibling_rule", on)
    if not rule["older_siblings_counted"] or not c.get("supported", False) or child(c, on):
        return False
    return on <= fiscal_end(c["birth_date"], value("third_child_sibling_age_cap", on)["counted_until_fy_end_of_age"])


def threshold(rule, household):
    elderly = int(household.get("elderly_dependents", 0))
    others = int(household.get("dependents", 0)) - elderly
    return rule["base"] + others * rule["per_dependent"] + elderly * rule["per_elderly_dependent"]


def amount(household, as_of):
    on = date.fromisoformat(as_of).replace(day=1)
    rates = value("amount_by_age_and_order", on)
    caps = value("eligible_child_age_cap", on)
    kids = sorted((c for c in household.get("children", [])
                   if date.fromisoformat(c["birth_date"]) < on
                   and ((child(c, on) and c.get("in_care", True)) or older(c, on))),
                  key=lambda c: (c["birth_date"], c.get("id", "")))
    payments = []
    for rank, c in enumerate(kids, 1):
        if not child(c, on) or on > fiscal_end(c["birth_date"], caps["payable_until_fy_end_of_age"]):
            continue
        third = rank >= rates["third_plus_from_order"]
        if "third_plus" in rates:
            yen = rates["third_plus"] if third else rates["under_3"] if under_three(c["birth_date"], on) else rates["age_3_plus"]
        elif under_three(c["birth_date"], on):
            yen = rates["under_3"]
        elif on <= fiscal_end(c["birth_date"], rates["primary_end_fy_age"]):
            yen = rates["age_3_to_primary_end_third_plus"] if third else rates["age_3_to_primary_end"]
        else:
            yen = rates["lower_secondary"]
        payments.append(yen)
    limit = value("income_limit", on)
    if payments and limit is not None:
        year = on.year - (2 if on.month <= 5 else 1)
        income = household["income"][str(year)]
        if income >= threshold(limit, household):
            upper = value("income_upper_limit", on)
            if upper is not None and income < threshold(upper, household):
                return len(payments) * value("tokurei_kyufu", on)["per_payable_child"]
            return 0
    return sum(payments)


def documents(household, as_of):
    on = date.fromisoformat(as_of)
    claimant = household.get("claimant", {})
    kids = [c for c in household.get("children", []) if date.fromisoformat(c["birth_date"]) <= on]
    year = str(on.year - (1 if on.month <= 4 else 0))
    conditions = {"always": True, "claimant_employee": bool(claimant.get("employee", False)),
                  "no_jan1_residence_here": not claimant.get("jan1_resident_here", {}).get(year, True),
                  "counted_older_sibling": any(child(c, on) and c.get("in_care", True) for c in kids)
                  and any(older(c, on) for c in kids)}
    return sorted(r["type"] for r in value("required_documents", on) if conditions[r["when"]])


def hold(application, as_of):
    missing = sorted(set(documents(application["household"], as_of)) - set(application.get("submitted", [])))
    return {"status": "hold" if missing else "accept", "missing": missing}
