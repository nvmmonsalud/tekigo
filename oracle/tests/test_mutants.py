import _support  # noqa: F401
import json
import unittest

from oracle import jidouteate as J
from oracle.cases import AMOUNT_CASES, INTAKE_CASES, PAYMENT_CASES
from oracle.mutants import INTAKE_MUTANTS, MUTANTS, build


def killing_cases(oracle):
    """IDs of table cases on which `oracle` disagrees with the hand-derived expectation (or crashes)."""
    killed = []
    for c in AMOUNT_CASES:
        try:
            ok = oracle.monthly_amount(c["household"], c["as_of"]) == c["expected"]
        except Exception:
            ok = False
        if not ok:
            killed.append(c["id"])
    for c in PAYMENT_CASES:
        try:
            ok = oracle.payment_months(c["as_of"]) == c["expected"]
        except Exception:
            ok = False
        if not ok:
            killed.append(c["id"])
    for c in INTAKE_CASES:
        try:
            ok = (oracle.check_application(c["application"], c["as_of"]) == c["expected"]
                  and oracle.required_documents(c["application"]["household"], c["as_of"]) == c["required"])
        except Exception:
            ok = False
        if not ok:
            killed.append(c["id"])
    return killed


def kill_table():
    return {name: killing_cases(build(name)) for name in MUTANTS}


class TestMutants(unittest.TestCase):
    def test_supported_sibling_regression_kills_care_mutant(self):
        killed = killing_cases(build("siblings_require_in_care"))
        for case in ("A58", "A62", "I18"):
            self.assertIn(case, killed)

    def test_pre_reform_income_mutant_attacks_required_amount_id(self):
        spec = J.PARAMS_PATH.parents[1] / "data" / "spec" / "v2.0.json"
        required = {r["id"] for r in json.loads(spec.read_text())["requirements"]
                    if r["class"]["general"] == "required"}
        self.assertIn("0270201", required)
        self.assertIn("0270201", MUTANTS["no_income_limit_before_reform"][1])
        pre = [c for c in AMOUNT_CASES if c["as_of"] < J.REFORM.isoformat()]
        mutant = build("no_income_limit_before_reform")
        self.assertTrue(any(mutant.monthly_amount(c["household"], c["as_of"]) != c["expected"] for c in pre))

    def test_reference_survives_its_own_table(self):
        self.assertEqual(killing_cases(J.ORACLE), [])

    def test_enough_mutants(self):
        self.assertGreaterEqual(len(MUTANTS), 11)
        self.assertGreaterEqual(len(INTAKE_MUTANTS), 3)
        for name in ("missing_document_accepted", "kakuninsho_before_reform", "kakuninsho_not_for_19_22",
                     "age_cap_plus_one", "siblings_19_22_not_counted", "third_child_15000",
                     "income_limit_after_reform"):
            self.assertIn(name, MUTANTS)
        for name, (_, ids) in MUTANTS.items():
            self.assertTrue(ids, name)

    def test_every_mutant_killed(self):
        for name, killed in kill_table().items():
            with self.subTest(name):
                self.assertTrue(killed, f"mutant {name} survived every table case")

    def test_mutants_are_killed_by_value_not_by_crashing(self):
        """A mutant should lose on a wrong answer, not because the table input made it raise."""
        for name in MUTANTS:
            m = build(name)
            wrong_value = False
            for c in AMOUNT_CASES:
                try:
                    wrong_value |= m.monthly_amount(c["household"], c["as_of"]) != c["expected"]
                except Exception:
                    pass
            for c in PAYMENT_CASES:
                wrong_value |= m.payment_months(c["as_of"]) != c["expected"]
            for c in INTAKE_CASES:
                try:
                    wrong_value |= m.check_application(c["application"], c["as_of"]) != c["expected"]
                except Exception:
                    pass
            with self.subTest(name):
                self.assertTrue(wrong_value)


if __name__ == "__main__":
    for name, killed in kill_table().items():
        print(f"{name:42s} {len(killed):3d}  {' '.join(killed)}")
