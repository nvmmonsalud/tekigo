"""jidou-kit core: shared 児童手当 rules and the 申請管理 envelope (stdlib only, no network, no model).

Every legal number comes from `law.json` next to this file, an exact copy of `params/jidouteate_law.json`
(each entry cites its source). This module holds the rules that combine them. It carries no 機能ID citation:
each work-item module wraps the functions it needs and cites its own IDs there (see README.md).

Inputs are synthetic structured JSON only: no names, addresses, My Number or images.
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

LAW_PATH = Path(__file__).resolve().parent / "law.json"
_LAW_CACHE = {}


class OutOfDomain(ValueError):
    """The date is earlier than the first verified law entry the answer needs."""


class EnvelopeError(ValueError):
    """The 申請管理 envelope does not follow docs/contracts/SHINSEI-ENVELOPE.md."""


# ---------------------------------------------------------------------------------------------- law parameters
def load_law(path=LAW_PATH):
    """The law parameter file as a dict (cached per path)."""
    key = str(path)
    if key not in _LAW_CACHE:
        _LAW_CACHE[key] = json.loads(Path(path).read_text(encoding="utf-8"))
    return _LAW_CACHE[key]


def law_value(name, on, law=None):
    """Value of parameter `name` in force on `on` (None if abolished). OutOfDomain before its first entry."""
    law = law if law is not None else load_law()
    on = to_date(on).isoformat()
    live = [e for e in law.get(name, []) if e["effective_from"] <= on]
    if not live:
        raise OutOfDomain("%s: no verified entry in force on %s" % (name, on))
    return live[-1]["value"]


def law_value_or_none(name, on, law=None):
    try:
        return law_value(name, on, law)
    except OutOfDomain:
        return None


def reform_date(law=None):
    """The 2024 reform date, read from law.json: when `third_child_sibling_rule` starts counting older siblings."""
    law = law if law is not None else load_law()
    for e in law["third_child_sibling_rule"]:
        if e["value"].get("older_siblings_counted"):
            return to_date(e["effective_from"])
    raise ValueError("law.json has no reform entry")


# ---------------------------------------------------------------------------------------------- date helpers
def to_date(value):
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValueError("expected a YYYY-MM-DD date string")
    return date.fromisoformat(value)


def month_start(value):
    d = to_date(value)
    return date(d.year, d.month, 1)


def age_reached_on(birth, n):
    """年齢計算ニ関スル法律: age n is reached the day before the nth birthday (民法第143条 for 29 Feb births)."""
    birth = to_date(birth)
    year = birth.year + n
    if birth.month == 2 and birth.day == 29 and not _leap(year):
        # The anniversary would be 1 March; the period ends the day before it, the last day of February.
        return date(year, 2, 28)
    return date(year, birth.month, birth.day) - timedelta(days=1)


def _leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def fy_end_of_age(birth, n):
    """N歳に達する日以後の最初の3月31日."""
    reached = age_reached_on(birth, n)
    candidate = date(reached.year, 3, 31)
    return candidate if reached <= candidate else date(reached.year + 1, 3, 31)


# ---------------------------------------------------------------------------------------------- household rules
def _born_before(child, first):
    return to_date(child["birth_date"]) < first


def is_child(child, on, law=None):
    """児童 (法第3条): up to the FY end of the age cap in law.json."""
    cap = law_value("eligible_child_age_cap", on, law)["child_until_fy_end_of_age"]
    return to_date(on) <= fy_end_of_age(child["birth_date"], cap)


def is_payable(child, on, law=None):
    cap = law_value("eligible_child_age_cap", on, law)["payable_until_fy_end_of_age"]
    return is_child(child, on, law) and to_date(on) <= fy_end_of_age(child["birth_date"], cap)


def counted_older_sibling(child, on, law=None):
    """A supported 兄姉等 past the 児童 cap and within the sibling cap, when the rule in force counts them."""
    rule = law_value("third_child_sibling_rule", on, law)
    if not rule.get("older_siblings_counted"):
        return False
    if not bool(child.get("supported", False)):
        return False
    cap = law_value_or_none("third_child_sibling_age_cap", on, law)
    if cap is None:
        return False
    on = to_date(on)
    return (not is_child(child, on, law)) and on <= fy_end_of_age(child["birth_date"], cap["counted_until_fy_end_of_age"])


def counted_children(household, first, law=None):
    """Children counted for the birth order (第3子以降), oldest first; stable on the synthetic id."""
    out = []
    for child in household.get("children", []):
        if not _born_before(child, first):
            continue
        in_care_child = is_child(child, first, law) and child.get("in_care", True)
        if in_care_child or counted_older_sibling(child, first, law):
            out.append(child)
    return sorted(out, key=lambda c: (to_date(c["birth_date"]), c.get("id", "")))


def _under_3(child, first):
    return age_reached_on(child["birth_date"], 3) >= first


def child_rate(child, rank, first, law=None):
    table = law_value("amount_by_age_and_order", first, law)
    third = rank >= table["third_plus_from_order"]
    if "third_plus" in table:  # the post-reform table
        if third:
            return table["third_plus"]
        return table["under_3"] if _under_3(child, first) else table["age_3_plus"]
    if _under_3(child, first):
        return table["under_3"]
    if first <= fy_end_of_age(child["birth_date"], table["primary_end_fy_age"]):
        return table["age_3_to_primary_end_third_plus"] if third else table["age_3_to_primary_end"]
    return table["lower_secondary"]


def _income_limit(spec, household):
    n = int(household.get("dependents", 0))
    e = int(household.get("elderly_dependents", 0))
    return spec["base"] + spec["per_dependent"] * (n - e) + spec["per_elderly_dependent"] * e


def income_status(household, first, law=None):
    """'none' (no limit in force) | 'under' | 'tokurei' | 'over'. Income year: previous year; Jan-May, the one before."""
    limit = law_value("income_limit", first, law)
    if limit is None:
        return "none"
    year = str(first.year - 2 if first.month <= 5 else first.year - 1)
    income = household.get("income", {}).get(year)
    if income is None:
        raise ValueError("household %s: no income for %s" % (household.get("id"), year))
    if income < _income_limit(limit, household):
        return "under"
    upper = law_value_or_none("income_upper_limit", first, law)
    if upper is not None and income < _income_limit(upper, household):
        return "tokurei"
    return "over"


def explain_month(household, as_of, law=None):
    """Per-child 支給対象 / 算定対象 judgment and amount for the month containing as_of (judged on its 1st day)."""
    first = month_start(as_of)
    law_value("amount_by_age_and_order", first, law)  # OutOfDomain before the first verified table
    rows = []
    for rank, child in enumerate(counted_children(household, first, law), 1):
        payable = is_payable(child, first, law)
        rows.append({"id": child.get("id"), "rank": rank, "payable": payable,
                     "amount": child_rate(child, rank, first, law) if payable else 0})
    status = income_status(household, first, law) if any(r["payable"] for r in rows) else "none"
    if status == "tokurei":
        per = law_value("tokurei_kyufu", first, law)["per_payable_child"]
        for r in rows:
            r["amount"] = per if r["payable"] else 0
    elif status == "over":
        for r in rows:
            r["amount"] = 0
    regime = "post" if first >= reform_date(law) else "pre"
    return {"month": first.strftime("%Y-%m"), "regime": regime, "income_status": status,
            "children": rows, "total": sum(r["amount"] for r in rows)}


# ---------------------------------------------------------------------------------------------- documents
def _validate_household(household, as_of):
    if not isinstance(household, dict):
        raise ValueError("household must be a dict")
    claimant = household.get("claimant")
    if not isinstance(claimant, dict):
        raise ValueError("household.claimant must be a dict")
    if type(claimant.get("employee")) is not bool:
        raise ValueError("household.claimant.employee must be a bool")
    residence = claimant.get("jan1_resident_here")
    if not isinstance(residence, dict):
        raise ValueError("household.claimant.jan1_resident_here must be a dict")
    year = str(income_certificate_year(as_of))
    if year in residence and type(residence[year]) is not bool:
        raise ValueError("household.claimant.jan1_resident_here.%s must be a bool" % year)
    children = household.get("children")
    if not isinstance(children, list):
        raise ValueError("household.children must be a list")
    for child in children:
        if not isinstance(child, dict):
            raise ValueError("household.children entries must be dicts")
        for flag in ("supported", "in_care"):
            if flag in child and type(child[flag]) is not bool:
                raise ValueError("household.children.%s must be a bool" % flag)


def income_certificate_year(as_of):
    """The 1 January that matters: this year's; for January-April applications, last year's."""
    d = to_date(as_of)
    return d.year - 1 if d.month <= 4 else d.year


def _needs(rule, household, as_of, law):
    when = rule["when"]
    claimant = household["claimant"]
    if when == "always":
        return True
    if when == "claimant_employee":
        return claimant["employee"] is True
    if when == "no_jan1_residence_here":
        return not claimant["jan1_resident_here"].get(str(income_certificate_year(as_of)), True)
    if when == "counted_older_sibling":
        d = to_date(as_of)
        kids = [c for c in household["children"] if to_date(c["birth_date"]) <= d]
        has_child = any(is_child(c, d, law) and c.get("in_care", True) for c in kids)
        return has_child and any(counted_older_sibling(c, d, law) for c in kids)
    raise ValueError("unknown document rule %r" % when)


def required_document_types(household, as_of, law=None):
    """Sorted document types a 認定請求 filed on as_of must attach (law.json `required_documents`)."""
    _validate_household(household, as_of)
    rules = law_value("required_documents", as_of, law)
    return sorted(r["type"] for r in rules if _needs(r, household, as_of, law))


def document_label(doc_type, as_of, law=None):
    """label_ja of a document type in the list in force on as_of; else the latest label law.json gives it."""
    for rule in law_value("required_documents", as_of, law):
        if rule["type"] == doc_type:
            return rule["label_ja"]
    law = law if law is not None else load_law()
    for entry in reversed(law["required_documents"]):
        for rule in entry["value"]:
            if rule["type"] == doc_type:
                return rule["label_ja"]
    raise ValueError("unknown document type %r" % doc_type)


def check_documents(application, as_of, law=None):
    """{"status": "accept" | "hold", "missing": [document type]} for an application filed on as_of."""
    if not isinstance(application, dict):
        raise ValueError("application must be a dict")
    submitted = application.get("submitted")
    if not isinstance(submitted, list) or not all(isinstance(doc, str) for doc in submitted):
        raise ValueError("application.submitted must be a list of strings")
    need = required_document_types(application.get("household"), as_of, law)
    have = set(submitted)
    missing = sorted(t for t in need if t not in have)
    return {"status": "hold" if missing else "accept", "missing": missing}


# ---------------------------------------------------------------------------------------------- 申請管理 envelope
SHINSEI_REQUIRED = ("市区町村コード", "受付番号", "最新フラグ", "手続コード", "手続名称", "形式審査年月日",
                    "削除フラグ", "操作者ID", "操作年月日", "操作時刻")
SHINSEI_OPTIONAL = ("手続名称通称", "宛名番号", "指定都市_行政区等コード", "形式審査時刻")
SHINSEI_CONST = {"市区町村コード": "999999", "最新フラグ": "1", "手続コード": "SYN-027-NINTEISEIKYU",
                 "手続名称": "児童手当等の受給資格及び児童手当の額についての認定請求",
                 "手続名称通称": "児童手当の認定請求", "削除フラグ": "0"}
SHINSEI_PATTERN = {"受付番号": r"SYN[0-9]{12}", "宛名番号": r"SYN[0-9]{12}", "指定都市_行政区等コード": r"SYN[!-~]{0,9}",
                   "形式審査年月日": r"[0-9]{4}-[0-9]{2}-[0-9]{2}", "操作年月日": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
                   "形式審査時刻": r"[0-9]{2}:[0-9]{2}:[0-9]{2}", "操作時刻": r"[0-9]{2}:[0-9]{2}:[0-9]{2}",
                   "操作者ID": r"[!-~]{1,10}"}


def parse_envelope(envelope):
    """Validate a 申請管理 envelope; return (shinsei, application, as_of). as_of = 形式審査年月日."""
    if not isinstance(envelope, dict) or set(envelope) != {"shinsei", "application"}:
        raise EnvelopeError("envelope must be exactly {shinsei, application}")
    shinsei, application = envelope["shinsei"], envelope["application"]
    if not isinstance(shinsei, dict):
        raise EnvelopeError("shinsei must be an object")
    missing = [k for k in SHINSEI_REQUIRED if k not in shinsei]
    extra = [k for k in shinsei if k not in SHINSEI_REQUIRED + SHINSEI_OPTIONAL]
    if missing or extra:
        raise EnvelopeError("shinsei keys: missing %s, unexpected %s" % (missing, extra))
    for key, value in shinsei.items():
        if not isinstance(value, str):
            raise EnvelopeError("shinsei.%s must be a string" % key)
        if key in SHINSEI_CONST and value != SHINSEI_CONST[key]:
            raise EnvelopeError("shinsei.%s must be %r" % (key, SHINSEI_CONST[key]))
        if key in SHINSEI_PATTERN and not re.fullmatch(SHINSEI_PATTERN[key], value):
            raise EnvelopeError("shinsei.%s has an invalid format" % key)
    try:
        as_of = to_date(shinsei["形式審査年月日"]).isoformat()
        to_date(shinsei["操作年月日"])
    except ValueError:
        raise EnvelopeError("shinsei dates must be valid YYYY-MM-DD")
    if not isinstance(application, dict) or set(application) != {"household", "submitted"}:
        raise EnvelopeError("application must be exactly {household, submitted}")
    return shinsei, application, as_of


def jichitai_comment(missing, as_of, law=None):
    """`不備書類種別: ` then `type（label）` per missing type joined by ` / ` (as the generated samples; "" if none)."""
    if not missing:
        return ""
    return "不備書類種別: " + " / ".join("%s（%s）" % (t, document_label(t, as_of, law)) for t in missing)


def shinsei_response(result, as_of, law=None):
    """The check result plus the 申請管理 status: accept -> 完了, hold -> 要再申請."""
    out = {"status": result["status"], "missing": list(result["missing"])}
    out["shinsei_status"] = "要再申請" if result["status"] == "hold" else "完了"
    out["jichitai_comment"] = jichitai_comment(out["missing"], as_of, law)
    return out
