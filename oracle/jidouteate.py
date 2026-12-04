"""Reference oracle for 児童手当 (TK-2). Pure, stdlib only, no network, no model.

Every legal number is read from `params/jidouteate_law.json` (each entry cites its source verbatim). This module
holds only the *rules* that combine them, and each rule is one overridable method of `Oracle` so that
`oracle/mutants.py` can sabotage exactly one rule at a time.

Public API (module level, bound to the reference `ORACLE`):
    monthly_amount(household, as_of)     -> int yen for the calendar month containing as_of
    explain(household, as_of)            -> dict breakdown of the same month (per child)
    payment_months(as_of)                -> [months] in which 児童手当 is paid under the rules in force
    required_documents(household, as_of)  -> sorted [document type] a 認定請求 on as_of must attach
    check_application(application, as_of) -> {"status": "accept" | "hold", "missing": [document type]}
    generate_households(n, seed)          -> deterministic synthetic households (no PII)

Synthetic input shape (structured JSON only; no names, addresses, My Number, images):
    household = {
      "id": "H001",
      "children": [{"id": "c1", "birth_date": "2015-08-20",
                    "in_care": true,      # 監護・生計同一 by the claimant (default true)
                    "supported": false}], # 兄姉等 only: 監護相当・生計費の負担 (default false)
      "income": {"2023": 3000000},        # claimant's 所得 per calendar year, after the 施行令 deductions
      "dependents": 2,                    # 扶養親族等 + non-dependent 児童, as counted for the 施行令
      "elderly_dependents": 0,            # of which 70+ 同一生計配偶者 / 老人扶養親族 (44万 each)
      "claimant": {"employee": true,      # 被用者 (会社員など); 公務員 are out of scope
                   "jan1_resident_here": {"2024": true}}
    }
    application = {"household": household, "submitted": ["ninteiseikyusho", ...]}

Modelling conventions (not legal numbers; stated so a reviewer can disagree with them):
  * Month M is judged on its first day F. A child counts in M only if born before F (born in an earlier month):
    payment starts the month after the claim (法第8条第2項) and the claim follows the birth.
  * An age cap "FY end of age N" (N歳に達する日以後の最初の3月31日) includes M iff F <= that 31 March.
  * 3歳未満 in M iff the day the child reaches 3 is on or after F (so a child born on the 1st moves to the
    3歳以上 rate in its birthday month, as 第6条 「月の初日に生まれた児童」 requires).
  * Order (第3子以降) is counted oldest first; equal birth dates use the synthetic id as a stable tie-break.
    Twins can straddle the 2nd/3rd-child boundary and receive different per-child rates.
  * Only 個人受給資格者 are modelled: no 法人, 施設等受給資格者, 施設入所等児童 or 延長者等.
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

PARAMS_PATH = Path(__file__).resolve().parents[1] / "params" / "jidouteate_law.json"
REFORM = date(2024, 10, 1)


class OutOfDomain(ValueError):
    """as_of is earlier than the first entry this lane verified for a parameter the answer needs."""


def load_params(path=PARAMS_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def to_date(d):
    if isinstance(d, date):
        return d
    return date.fromisoformat(d)


def month_start(d):
    d = to_date(d)
    return date(d.year, d.month, 1)


class Oracle:
    name = "reference"

    def __init__(self, params=None):
        self.params = params if params is not None else load_params()

    # ------------------------------------------------------------------ parameters
    def param(self, name, on):
        """Value of `name` in force on date `on` (None for an abolished param). Raises OutOfDomain if no entry yet."""
        on = to_date(on).isoformat()
        live = [e for e in self.params.get(name, []) if e["effective_from"] <= on]
        if not live:
            raise OutOfDomain(f"{name}: no verified entry in force on {on}")
        return live[-1]["value"]

    def param_or_none(self, name, on):
        try:
            return self.param(name, on)
        except OutOfDomain:
            return None

    # ------------------------------------------------------------------ age arithmetic (年齢計算ニ関スル法律)
    def reached(self, birth, n):
        """The day a person born on `birth` reaches age n: the day before the nth birthday."""
        birth = to_date(birth)
        try:
            return date(birth.year + n, birth.month, birth.day) - timedelta(days=1)
        except ValueError:  # born 29 Feb, no 29 Feb in that year: the period ends on the last day of February
            return date(birth.year + n, 2, 28)

    def fy_end(self, birth, n):
        """N歳に達する日以後の最初の3月31日."""
        r = self.reached(birth, n)
        end = date(r.year, 3, 31)
        return end if r <= end else date(r.year + 1, 3, 31)

    def is_under_3(self, birth, first):
        return self.reached(birth, 3) >= first

    # ------------------------------------------------------------------ who counts
    def regime(self, first):
        return "post" if first >= REFORM else "pre"

    def exists(self, c, first):
        return to_date(c["birth_date"]) < first

    def is_child(self, c, first):
        """児童 (第3条): through the FY end of the age cap."""
        cap = self.param("eligible_child_age_cap", first)["child_until_fy_end_of_age"]
        return first <= self.fy_end(c["birth_date"], cap)

    def is_payable(self, c, first):
        cap = self.param("eligible_child_age_cap", first)["payable_until_fy_end_of_age"]
        return self.is_child(c, first) and first <= self.fy_end(c["birth_date"], cap)

    def in_sibling_window(self, c, first):
        """A 兄姉等 in the 18-22 window: past the FY end of the child cap, within the 22 cap (post-reform only)."""
        cap22 = self.param_or_none("third_child_sibling_age_cap", first)
        if cap22 is None:
            return False
        return (not self.is_child(c, first)) and first <= self.fy_end(c["birth_date"], cap22["counted_until_fy_end_of_age"])

    def sibling_counts(self, c, first):
        rule = self.param("third_child_sibling_rule", first)
        return bool(rule["older_siblings_counted"]) and bool(c.get("supported", False)) and self.in_sibling_window(c, first)

    def counted(self, household, first):
        """Children counted for 第3子以降, oldest first."""
        out = []
        for c in household.get("children", []):
            if not self.exists(c, first):
                continue
            # 法第6条第2項第2号 / 規則第1条の3の2第2項: supported already means both
            # 監護相当 and 生計費負担. The separate 児童 care condition does not apply to 兄姉等.
            if (self.is_child(c, first) and c.get("in_care", True)) or self.sibling_counts(c, first):
                out.append(c)
        return self.order(out)

    def order(self, children):
        return sorted(children, key=lambda c: (to_date(c["birth_date"]), c.get("id", "")))

    # ------------------------------------------------------------------ amounts
    def amounts(self, first):
        return self.param("amount_by_age_and_order", first)

    def child_amount(self, c, rank, first):
        a = self.amounts(first)
        third = rank >= a["third_plus_from_order"]
        birth = c["birth_date"]
        if self.regime(first) == "post":
            if third:
                return a["third_plus"]
            return a["under_3"] if self.is_under_3(birth, first) else a["age_3_plus"]
        if self.is_under_3(birth, first):
            return a["under_3"]
        if first <= self.fy_end(birth, a["primary_end_fy_age"]):
            return a["age_3_to_primary_end_third_plus"] if third else a["age_3_to_primary_end"]
        return a["lower_secondary"]

    # ------------------------------------------------------------------ income (pre-reform only)
    def income_year(self, first):
        return first.year - 2 if first.month <= 5 else first.year - 1

    def limit(self, spec, household):
        n = int(household.get("dependents", 0))
        e = int(household.get("elderly_dependents", 0))
        return spec["base"] + spec["per_dependent"] * (n - e) + spec["per_elderly_dependent"] * e

    def income_status(self, household, first):
        """'none' (no limit in force) | 'under' | 'tokurei' (limit <= income < upper) | 'over'."""
        lim = self.param("income_limit", first)
        if lim is None:
            return "none"
        year = str(self.income_year(first))
        income = household.get("income", {}).get(year)
        if income is None:
            raise ValueError(f"household {household.get('id')}: no income for {year}, needed for {first:%Y-%m}")
        if income < self.limit(lim, household):
            return "under"
        upper = self.param("income_upper_limit", first)
        if upper is not None and income < self.limit(upper, household):
            return "tokurei"
        return "over"

    # ------------------------------------------------------------------ the month
    def explain(self, household, as_of):
        first = month_start(as_of)
        self.amounts(first)  # OutOfDomain before the first verified entry, even for a household with no children
        counted = self.counted(household, first)
        rows = []
        for rank, c in enumerate(counted, 1):
            payable = self.is_payable(c, first)
            rows.append({"id": c.get("id"), "rank": rank, "payable": payable,
                         "amount": self.child_amount(c, rank, first) if payable else 0})
        payable_n = sum(1 for r in rows if r["payable"])
        status = self.income_status(household, first) if payable_n else "none"
        if status == "tokurei":
            per = self.param("tokurei_kyufu", first)["per_payable_child"]
            for r in rows:
                r["amount"] = per if r["payable"] else 0
        elif status == "over":
            for r in rows:
                r["amount"] = 0
        return {"month": first.strftime("%Y-%m"), "regime": self.regime(first), "income_status": status,
                "children": rows, "total": sum(r["amount"] for r in rows)}

    def monthly_amount(self, household, as_of):
        return self.explain(household, as_of)["total"]

    def payment_months(self, as_of):
        return list(self.param("payment_months", month_start(as_of)))

    # ------------------------------------------------------------------ intake checker (0270203 / 0270217 / 0270410)
    def income_reference_year(self, as_of):
        as_of = to_date(as_of)
        return as_of.year - 1 if as_of.month <= 4 else as_of.year

    def has_counted_older_sibling(self, household, as_of):
        """On the application date: a supported 兄姉等 in the 18-22 window, with at least one 児童 in care."""
        d = to_date(as_of)
        kids = [c for c in household.get("children", []) if to_date(c["birth_date"]) <= d]
        if not any(self.is_child(c, d) and c.get("in_care", True) for c in kids):
            return False
        return any(self.sibling_counts(c, d) for c in kids)

    def document_needed(self, rule, household, as_of):
        when = rule["when"]
        claimant = household.get("claimant", {})
        if when == "always":
            return True
        if when == "claimant_employee":
            return bool(claimant.get("employee", False))
        if when == "no_jan1_residence_here":
            year = str(self.income_reference_year(as_of))
            return not claimant.get("jan1_resident_here", {}).get(year, True)
        if when == "counted_older_sibling":
            return self.has_counted_older_sibling(household, as_of)
        raise ValueError(f"unknown document rule {when!r}")

    def required_documents(self, household, as_of):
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
        year = str(self.income_reference_year(as_of))
        if year in residence and type(residence[year]) is not bool:
            raise ValueError(f"household.claimant.jan1_resident_here.{year} must be a bool")
        children = household.get("children")
        if not isinstance(children, list):
            raise ValueError("household.children must be a list")
        for child in children:
            if not isinstance(child, dict):
                raise ValueError("household.children entries must be dicts")
            for flag in ("supported", "in_care"):
                if flag in child and type(child[flag]) is not bool:
                    raise ValueError(f"household.children.{flag} must be a bool")
        rules = self.param("required_documents", to_date(as_of))
        return sorted(r["type"] for r in rules if self.document_needed(r, household, as_of))

    def check_application(self, application, as_of):
        submitted = application.get("submitted")
        if not isinstance(submitted, list) or not all(isinstance(doc, str) for doc in submitted):
            raise ValueError("application.submitted must be a list of strings")
        need = self.required_documents(application.get("household"), as_of)
        have = set(submitted)
        missing = sorted(t for t in need if t not in have)
        return {"status": "hold" if missing else "accept", "missing": missing}


# ---------------------------------------------------------------------- synthetic household generator
DEFAULT_SEED = 20241001


def generate_households(n=200, seed=DEFAULT_SEED):
    """Deterministic synthetic households around the 2024-10-01 reform. Fixed seed; no names or identifiers."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        k = rng.choice([1, 1, 2, 2, 2, 3, 3, 4])
        births = []
        # eldest between 1999 and 2023, younger ones 1-6 years apart; ~1 in 6 born on the 1st (age-boundary cases)
        y = rng.randint(1999, 2023)
        for _ in range(k):
            m = rng.randint(1, 12)
            d = 1 if rng.random() < 1 / 6 else rng.randint(2, 28)
            if m == 4 and rng.random() < 0.3:
                d = rng.choice([1, 2])
            births.append(date(min(y, 2024), m, d))
            y += rng.randint(1, 6)
        children = []
        for j, b in enumerate(sorted(births)):
            children.append({"id": f"c{j + 1}", "birth_date": b.isoformat(),
                             "in_care": rng.random() > 0.05,
                             "supported": rng.random() < 0.6})
        deps = len(children) + rng.choice([0, 1])
        elderly = 1 if rng.random() < 0.1 else 0
        base = rng.choice([3_000_000, 6_000_000, 6_220_000 + 380_000 * deps, 7_500_000,
                           8_580_000 + 380_000 * deps, 11_000_000])
        income = {str(yr): max(0, base + rng.randint(-300_000, 300_000)) for yr in range(2020, 2027)}
        out.append({
            "id": f"G{i + 1:04d}",
            "children": children,
            "income": income,
            "dependents": deps,
            "elderly_dependents": min(elderly, deps),
            "claimant": {"employee": rng.random() < 0.7,
                         "jan1_resident_here": {str(yr): rng.random() > 0.1 for yr in range(2020, 2027)}},
        })
    return out


ORACLE = Oracle()
monthly_amount = ORACLE.monthly_amount
explain = ORACLE.explain
payment_months = ORACLE.payment_months
required_documents = ORACLE.required_documents
check_application = ORACLE.check_application
