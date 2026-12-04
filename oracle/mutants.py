"""Named sabotage mutants of the reference oracle (TK-2).

Each mutant is an `Oracle` subclass that breaks exactly ONE rule, the way a plausible implementation bug would.
`oracle/tests/test_mutants.py` requires the oracle's own table cases to kill every one of them (at least one case
disagrees with the hand-derived expectation). The prover (TK-4) can reuse the names and `ids` to say which
機能ID a surviving mutant would leave unproven.

    from oracle.mutants import MUTANTS, build
    m = build("third_child_15000")      # an Oracle with that one bug
    m.monthly_amount(household, "2024-10-15")
"""
import copy
from datetime import date

from oracle.jidouteate import Oracle, REFORM, month_start, to_date


def _params_with(params, name, on, mutate):
    """Deep copy of params with `mutate(value)` applied to the entry of `name` in force on `on`."""
    p = copy.deepcopy(params)
    live = [e for e in p[name] if e["effective_from"] <= on]
    mutate(live[-1]["value"])
    return p


# ---------------------------------------------------------------------- amount / eligibility mutants
class AgeCapPlusOne(Oracle):
    """Post-reform child paid through the FY end of age 19 instead of 18."""
    def __init__(self, params=None):
        super().__init__(params)
        def f(v):
            v["payable_until_fy_end_of_age"] = 19
            v["child_until_fy_end_of_age"] = 19
        self.params = _params_with(self.params, "eligible_child_age_cap", "2024-10-01", f)


class AgeCapMinusOne(Oracle):
    """Post-reform child paid only through the FY end of age 17."""
    def __init__(self, params=None):
        super().__init__(params)
        def f(v):
            v["payable_until_fy_end_of_age"] = 17
            v["child_until_fy_end_of_age"] = 17
        self.params = _params_with(self.params, "eligible_child_age_cap", "2024-10-01", f)


class SiblingsNotCounted(Oracle):
    """Post-reform: supported older siblings (18-22) are not counted toward 第3子."""
    def sibling_counts(self, c, first):
        return False


class SiblingsCountedWithoutSupport(Oracle):
    """Post-reform: every older sibling in the 18-22 window counts, supported or not."""
    def sibling_counts(self, c, first):
        rule = self.param("third_child_sibling_rule", first)
        return bool(rule["older_siblings_counted"]) and self.in_sibling_window(c, first)


class SiblingsRequireInCare(Oracle):
    """Incorrectly impose the 児童 care condition on a supported 兄姉等 (F8)."""
    def sibling_counts(self, c, first):
        return c.get("in_care", True) and super().sibling_counts(c, first)


class SiblingCap21(Oracle):
    """22-year rule off by one: siblings stop counting after the FY end of age 21 (0270412)."""
    def __init__(self, params=None):
        super().__init__(params)
        self.params = _params_with(self.params, "third_child_sibling_age_cap", "2024-10-01",
                                   lambda v: v.__setitem__("counted_until_fy_end_of_age", 21))


class ThirdChild15000(Oracle):
    """Post-reform 第3子以降 paid 15,000 instead of 30,000."""
    def __init__(self, params=None):
        super().__init__(params)
        self.params = _params_with(self.params, "amount_by_age_and_order", "2024-10-01",
                                   lambda v: v.__setitem__("third_plus", 15000))


class IncomeLimitAfterReform(Oracle):
    """The pre-reform income limit (and 特例給付) still applied after 2024-10-01."""
    def param(self, name, on):
        if name in ("income_limit", "income_upper_limit", "tokurei_kyufu") and to_date(on) >= REFORM:
            return super().param(name, date(2024, 9, 30))
        return super().param(name, on)


class NoIncomeLimitBeforeReform(Oracle):
    """The income limit ignored before the reform."""
    def income_status(self, household, first):
        return "none"


class IncomeLimitStrict(Oracle):
    """Boundary bug: income equal to the limit treated as under it (法第5条 says 以上 → not paid)."""
    def income_status(self, household, first):
        lim = self.param("income_limit", first)
        if lim is None:
            return "none"
        income = household["income"][str(self.income_year(first))]
        if income <= self.limit(lim, household):
            return "under"
        upper = self.param("income_upper_limit", first)
        if upper is not None and income < self.limit(upper, household):
            return "tokurei"
        return "over"


class ElderlyDependentAt38(Oracle):
    """Elderly dependents add 38万 instead of 44万 to the limits."""
    def limit(self, spec, household):
        return spec["base"] + spec["per_dependent"] * int(household.get("dependents", 0))


class IncomeYearCalendar(Oracle):
    """January-May months use the previous year's income instead of the year before (法第5条第1項 括弧書)."""
    def income_year(self, first):
        return first.year - 1


class TokureiMissing(Oracle):
    """特例給付 (5,000/child between the two limits) not paid."""
    def income_status(self, household, first):
        s = super().income_status(household, first)
        return "over" if s == "tokurei" else s


class ReformOneMonthEarly(Oracle):
    """Reform rules applied from 2024-09-01 (effective date off by one month)."""
    def param(self, name, on):
        on = to_date(on)
        if date(2024, 9, 1) <= on < REFORM:
            on = REFORM
        return super().param(name, on)

    def regime(self, first):
        return "post" if first >= date(2024, 9, 1) else "pre"


class OrderYoungestFirst(Oracle):
    """第3子 counted from the youngest child instead of the oldest."""
    def order(self, children):
        return list(reversed(super().order(children)))


class AgeByBirthday(Oracle):
    """Age reached on the birthday, not the day before: shifts FY caps by a year for 1 April births."""
    def reached(self, birth, n):
        birth = to_date(birth)
        try:
            return date(birth.year + n, birth.month, birth.day)
        except ValueError:
            return date(birth.year + n, 3, 1)


class ThreeYearSwitchIgnoresFirstOfMonth(Oracle):
    """Under-3 rate kept through the birthday month even for a child born on the 1st (第6条 月の初日)."""
    def is_under_3(self, birth, first):
        birth = to_date(birth)
        third = date(birth.year + 3, birth.month, 1)
        return first <= third


class PaymentMonthsUnchanged(Oracle):
    """Payment still in three periods (Feb/Jun/Oct) after the reform."""
    def payment_months(self, as_of):
        return list(self.param("payment_months", date(2024, 9, 30)))


# ---------------------------------------------------------------------- intake checker mutants
class MissingDocumentAccepted(Oracle):
    """An application with the 認定請求書 but other documents missing is accepted (breaks 0270203 / 0270217)."""
    def check_application(self, application, as_of):
        r = super().check_application(application, as_of)
        if "ninteiseikyusho" not in r["missing"]:
            return {"status": "accept", "missing": []}
        return r


class KakuninshoBeforeReform(Oracle):
    """確認書 demanded before 2024-10-01 for a supported older sibling (the document did not exist yet)."""
    def required_documents(self, household, as_of):
        docs = super().required_documents(household, as_of)
        d = to_date(as_of)
        if d < REFORM and any(c.get("supported") and not self.is_child(c, d) and
                              d <= self.fy_end(c["birth_date"], 22) for c in household.get("children", [])):
            docs = sorted(set(docs) | {"kakuninsho"})
        return docs


class KakuninshoNotFor19To22(Oracle):
    """確認書 demanded only while the counted sibling is 18 (forgotten for a counted 19-22 sibling)."""
    def has_counted_older_sibling(self, household, as_of):
        d = to_date(as_of)
        if not super().has_counted_older_sibling(household, as_of):
            return False
        return any(self.sibling_counts(c, d) and d < self.reached(c["birth_date"], 19)
                   for c in household.get("children", []) if c.get("in_care", True))


class KakuninshoWindowFrom19(Oracle):
    """Sibling window starts at age 19 instead of the FY end of age 18 (misses a just-graduated 18-year-old)."""
    def has_counted_older_sibling(self, household, as_of):
        d = to_date(as_of)
        if not super().has_counted_older_sibling(household, as_of):
            return False
        return any(self.sibling_counts(c, d) and d >= self.reached(c["birth_date"], 19)
                   for c in household.get("children", []) if c.get("in_care", True))


class IncomeCertificateWrongYear(Oracle):
    """Income certificate judged on 1 January of the application year even for January-April applications."""
    def income_reference_year(self, as_of):
        return to_date(as_of).year


class HealthInsuranceProofSkipped(Oracle):
    """被用者 not asked for the health-insurance document."""
    def document_needed(self, rule, household, as_of):
        if rule["when"] == "claimant_employee":
            return False
        return super().document_needed(rule, household, as_of)


class SubmittedDictKeys(Oracle):
    """Treat dictionary keys as submitted documents even when their values are false."""
    def check_application(self, application, as_of):
        application = copy.deepcopy(application)
        if isinstance(application.get("submitted"), dict):
            application["submitted"] = list(application["submitted"])
        return super().check_application(application, as_of)


class TruthyResidenceString(Oracle):
    """Treat a nonempty reference-year string as a true residence value."""
    def required_documents(self, household, as_of):
        household = copy.deepcopy(household)
        residence = household["claimant"]["jan1_resident_here"]
        year = str(self.income_reference_year(as_of))
        if isinstance(residence.get(year), str):
            residence[year] = bool(residence[year])
        return super().required_documents(household, as_of)


# These malformed-input mutants are exercised by the boundary tests, not the
# valid household probes used for the prover's law-behaviour mutant counts.
MALFORMED_INPUT_MUTANTS = {
    "submitted_dict_keys": SubmittedDictKeys,
    "truthy_residence_string": TruthyResidenceString,
}


# name -> (class, 機能IDs whose evidence this mutant attacks, the issue's wording where it names one)
MUTANTS = {
    "age_cap_plus_one": (AgeCapPlusOne, ["0270201", "0270413", "0270217"]),
    "age_cap_minus_one": (AgeCapMinusOne, ["0270201", "0270413", "0270217"]),
    "siblings_19_22_not_counted": (SiblingsNotCounted, ["0270201", "0270410"]),
    "siblings_counted_without_support": (SiblingsCountedWithoutSupport, ["0270201", "0270410"]),
    "siblings_require_in_care": (SiblingsRequireInCare, ["0270201", "0270410", "0270203", "0270217"]),
    "sibling_cap_21": (SiblingCap21, ["0270412"]),
    "third_child_15000": (ThirdChild15000, ["0270201", "0270238", "0270304"]),
    "income_limit_after_reform": (IncomeLimitAfterReform, ["0270212", "0270284"]),
    "no_income_limit_before_reform": (NoIncomeLimitBeforeReform, ["0270201", "0270212", "0270284"]),
    "income_limit_strict_gt": (IncomeLimitStrict, ["0270212"]),
    "elderly_dependent_at_38": (ElderlyDependentAt38, ["0270212", "0270284"]),
    "income_year_calendar": (IncomeYearCalendar, ["0270212"]),
    "tokurei_missing": (TokureiMissing, ["0270212", "0270304"]),
    "reform_one_month_early": (ReformOneMonthEarly, ["0270201", "0270304"]),
    "order_youngest_first": (OrderYoungestFirst, ["0270201", "0270238"]),
    "age_by_birthday": (AgeByBirthday, ["0270201", "0270412", "0270413"]),
    "three_year_switch_ignores_first_of_month": (ThreeYearSwitchIgnoresFirstOfMonth, ["0270201", "0270238"]),
    "payment_months_unchanged": (PaymentMonthsUnchanged, ["0270304"]),
    "missing_document_accepted": (MissingDocumentAccepted, ["0270203", "0270217", "0270396"]),
    "kakuninsho_before_reform": (KakuninshoBeforeReform, ["0270410", "0270203"]),
    "kakuninsho_not_for_19_22": (KakuninshoNotFor19To22, ["0270410", "0270203"]),
    "kakuninsho_window_from_19": (KakuninshoWindowFrom19, ["0270410", "0270203"]),
    "income_certificate_wrong_year": (IncomeCertificateWrongYear, ["0270203"]),
    "health_insurance_proof_skipped": (HealthInsuranceProofSkipped, ["0270203"]),
}

INTAKE_MUTANTS = ("missing_document_accepted", "kakuninsho_before_reform", "kakuninsho_not_for_19_22",
                  "kakuninsho_window_from_19", "income_certificate_wrong_year", "health_insurance_proof_skipped")


def build(name, params=None):
    cls, _ = MUTANTS[name]
    m = cls(params)
    m.name = name
    return m
