"""6.2 支払額算定 (児童手当 v2.0, general): payment amounts, computed and then registered or looked up.

The pre-2024-10 law remains available for historical calculation, including 特例給付.

Every legal number comes from `law.json` through `jidou_kit.core`: `amount_by_age_and_order`, `tokurei_kyufu`
(both applied by `core.explain_month`) and `payment_months`. Stdlib only. Synthetic structured JSON only.

Payment periods follow 法第8条第4項 as quoted in law.json (「…の各期に、それぞれの前月までの分を支払う」). A payment
in month P covers every month from the previous payment month through the month before P. The previous payment
month is judged under the schedule in force in that month. This one rule gives both regimes and the switch-over:

- pre-reform [2, 6, 10]: February pays October-January, June pays February-May, October pays June-September;
- the October 2024 payment pays June-September 2024 (June was a payment month under the old schedule);
- post-reform [2, 4, ..., 12]: each payment pays the two preceding months (December 2024 pays October-November).

law.json notes that the reference oracle does NOT model which months the October 2024 payment covered. That
part of `payment_period` is derived from the quoted statute text and is not oracle-verified.
"""
import copy
from datetime import date

from . import core


def _month(value):
    """A month as a date on its 1st, from `YYYY-MM`, `YYYY-MM-DD` or a date."""
    if isinstance(value, str) and len(value) == 7:
        value = value + "-01"
    return core.month_start(value)


def _previous_month(first):
    return date(first.year - 1, 12, 1) if first.month == 1 else date(first.year, first.month - 1, 1)


# 機能ID: 0270304
def explain(household, as_of):
    """支払額算定 for one month: per child rank, 支給対象 and amount (age band, birth order, 特例給付), and total."""
    return core.explain_month(household, as_of)


# 機能ID: 0270304
def monthly_amount(household, as_of):
    """The month's total 児童手当等 (児童手当, or 特例給付 before 2024-10) for the month containing as_of."""
    return explain(household, as_of)["total"]


# 機能ID: 0270304
def payment_months(as_of):
    """The 支払月 in force for the month containing as_of (law.json `payment_months`)."""
    return list(core.law_value("payment_months", core.month_start(as_of)))


def is_payment_month(month):
    first = _month(month)
    return first.month in payment_months(first)


# 機能ID: 0270304
def payment_period(pay_month):
    """The months (`YYYY-MM`, oldest first) a payment in `pay_month` covers: previous payment month .. month before."""
    first = _month(pay_month)
    if not is_payment_month(first):
        raise ValueError("%s is not a payment month (%s)" % (first.strftime("%Y-%m"), payment_months(first)))
    months = []
    m = _previous_month(first)
    while True:
        months.append(m)
        if is_payment_month(m):  # judged under the schedule in force in that month; OutOfDomain before 2022-10
            break
        m = _previous_month(m)
    return [x.strftime("%Y-%m") for x in reversed(months)]


# 機能ID: 0270304
def payment_amount(household, pay_month):
    """支払額 for the payment in `pay_month`: each covered month's explain() and their sum."""
    rows = [explain(household, month + "-01") for month in payment_period(pay_month)]
    return {"payment_month": _month(pay_month).strftime("%Y-%m"), "months": rows,
            "total": sum(row["total"] for row in rows)}


class PaymentLedger:
    """Registered 支払額 per claim and payment month (金額の登録・照会). In memory; synthetic claim ids only."""

    def __init__(self):
        self._records = {}

    # 機能ID: 0270304
    def register(self, claim_id, household, pay_month, registered_on, recalculate=False):
        """Compute and register the payment amount. A second registration needs recalculate=True and keeps history."""
        if not isinstance(claim_id, str) or not claim_id:
            raise ValueError("claim_id must be a non-empty string")
        result = payment_amount(household, pay_month)
        key = (claim_id, result["payment_month"])
        previous = self._records.get(key)
        if previous is not None and not recalculate:
            raise ValueError("payment for %s %s is already registered" % key)
        record = {"claim_id": claim_id, "payment_month": result["payment_month"],
                  "registered_on": core.to_date(registered_on).isoformat(),
                  "months": [{"month": r["month"], "total": r["total"]} for r in result["months"]],
                  "detail": result["months"], "total": result["total"],
                  "history": [] if previous is None else previous["history"] + [
                      {"registered_on": previous["registered_on"], "total": previous["total"]}]}
        self._records[key] = record
        return copy.deepcopy(record)

    # 機能ID: 0270304
    def inquire(self, claim_id, pay_month=None):
        """One registered payment (claim, month), or every payment of the claim oldest first when pay_month is None."""
        if pay_month is not None:
            key = (claim_id, _month(pay_month).strftime("%Y-%m"))
            if key not in self._records:
                raise KeyError("no payment registered for %s %s" % key)
            return copy.deepcopy(self._records[key])
        return [copy.deepcopy(r) for (cid, _), r in sorted(self._records.items()) if cid == claim_id]
