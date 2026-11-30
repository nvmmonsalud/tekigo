import _support  # noqa: F401
import copy
import hashlib
import json
import unittest

from oracle import jidouteate as J
from oracle.cases import AMOUNT_CASES, INTAKE_CASES, PAYMENT_CASES, hh, P1


class TestAmountTable(unittest.TestCase):
    def test_at_least_40_cases_straddling_the_reform(self):
        self.assertGreaterEqual(len(AMOUNT_CASES), 40)
        self.assertTrue(any(c["as_of"] < "2024-10-01" for c in AMOUNT_CASES))
        self.assertTrue(any(c["as_of"] >= "2024-10-01" for c in AMOUNT_CASES))
        self.assertEqual(len({c["id"] for c in AMOUNT_CASES}), len(AMOUNT_CASES))

    def test_table(self):
        for c in AMOUNT_CASES:
            with self.subTest(c["id"], why=c["why"]):
                got = J.monthly_amount(c["household"], c["as_of"])
                self.assertEqual(got, c["expected"], json.dumps(J.explain(c["household"], c["as_of"]), ensure_ascii=False))

    def test_payment_months(self):
        for c in PAYMENT_CASES:
            with self.subTest(c["id"]):
                self.assertEqual(J.payment_months(c["as_of"]), c["expected"])

    def test_pure(self):
        c = AMOUNT_CASES[20]
        before = copy.deepcopy(c["household"])
        a, b = J.monthly_amount(c["household"], c["as_of"]), J.monthly_amount(c["household"], c["as_of"])
        self.assertEqual(a, b)
        self.assertEqual(c["household"], before)

    def test_out_of_domain_refused_not_guessed(self):
        with self.assertRaises(J.OutOfDomain):
            J.monthly_amount(hh("X", P1), "2022-09-30")
        with self.assertRaises(J.OutOfDomain):
            J.monthly_amount(hh("X"), "2022-09-30")
        with self.assertRaises(J.OutOfDomain):
            J.required_documents(hh("X", P1), "2023-12-03")

    def test_missing_income_is_an_error_pre_reform_only(self):
        h = hh("X", P1, income={"2020": 1})
        with self.assertRaises(ValueError):
            J.monthly_amount(h, "2024-09-15")
        self.assertEqual(J.monthly_amount(h, "2024-10-15"), 10000)

    def test_age_reckoning(self):
        o = J.ORACLE
        self.assertEqual(o.reached("2006-04-01", 18).isoformat(), "2024-03-31")
        self.assertEqual(o.fy_end("2006-04-01", 18).isoformat(), "2024-03-31")
        self.assertEqual(o.fy_end("2006-04-02", 18).isoformat(), "2025-03-31")
        self.assertEqual(o.reached("2004-02-29", 18).isoformat(), "2022-02-28")
        self.assertEqual(o.reached("2004-02-29", 20).isoformat(), "2024-02-28")


class TestIntakeTable(unittest.TestCase):
    def test_at_least_12_cases(self):
        self.assertGreaterEqual(len(INTAKE_CASES), 12)

    def test_required_documents(self):
        for c in INTAKE_CASES:
            with self.subTest(c["id"], why=c["why"]):
                self.assertEqual(J.required_documents(c["application"]["household"], c["as_of"]), c["required"])

    def test_check_application(self):
        for c in INTAKE_CASES:
            with self.subTest(c["id"], why=c["why"]):
                r = J.check_application(c["application"], c["as_of"])
                self.assertEqual(r, c["expected"])
                self.assertEqual(set(r), {"status", "missing"})

    def test_no_accept_while_anything_missing(self):
        """0270217: never approve while a defect remains, on every generated application."""
        for h in J.generate_households(150):
            for as_of in ("2024-06-15", "2024-10-15", "2025-02-10"):
                need = J.required_documents(h, as_of)
                for drop in need:
                    r = J.check_application({"household": h, "submitted": [d for d in need if d != drop]}, as_of)
                    self.assertEqual(r["status"], "hold")
                    self.assertEqual(r["missing"], [drop])
                self.assertEqual(J.check_application({"household": h, "submitted": need}, as_of)["status"], "accept")


class TestGenerator(unittest.TestCase):
    # sha256 of the canonical JSON of generate_households(200, seed=20241001); pins determinism across runs
    PIN = "8a7aa0124dc322f7dca76915673d1f7aaf58ac343bd5b0a458b05692a097e7c2"

    def canon(self, hs):
        return hashlib.sha256(json.dumps(hs, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def test_deterministic(self):
        a, b = J.generate_households(200), J.generate_households(200)
        self.assertEqual(self.canon(a), self.canon(b))
        self.assertNotEqual(self.canon(a), self.canon(J.generate_households(200, seed=1)))
        if self.PIN:
            self.assertEqual(self.canon(a), self.PIN)

    def test_synthetic_only(self):
        allowed = {"id", "children", "income", "dependents", "elderly_dependents", "claimant"}
        for h in J.generate_households(200):
            self.assertEqual(set(h), allowed)
            self.assertRegex(h["id"], r"^G\d{4}$")
            for c in h["children"]:
                self.assertEqual(set(c), {"id", "birth_date", "in_care", "supported"})
            self.assertEqual(set(h["claimant"]), {"employee", "jan1_resident_here"})

    def test_invariants_on_generated_households(self):
        hs = J.generate_households(200)
        for h in hs:
            for as_of in ("2023-12-15", "2024-05-15", "2024-09-15", "2024-10-15", "2025-04-15", "2026-11-15"):
                a = J.monthly_amount(h, as_of)
                self.assertEqual(a % 5000, 0)
                self.assertGreaterEqual(a, 0)
            # after the reform income does not matter
            rich = dict(h, income={k: 50_000_000 for k in h["income"]})
            for as_of in ("2024-10-15", "2025-06-15"):
                self.assertEqual(J.monthly_amount(rich, as_of), J.monthly_amount(h, as_of))

    def test_generator_exercises_the_rules(self):
        """The generated set reaches each branch, so a prover comparing a SUT on it is not comparing zeros."""
        hs = J.generate_households(200)
        seen = set()
        for h in hs:
            for as_of in ("2024-09-15", "2024-10-15"):
                e = J.explain(h, as_of)
                seen.add((e["regime"], e["income_status"]))
                if any(r["amount"] == 30000 for r in e["children"]):
                    seen.add("third_30000")
                if any(c.get("supported") and J.ORACLE.sibling_counts(c, J.month_start(as_of)) for c in h["children"]):
                    seen.add("sibling_counted")
            if "kakuninsho" in J.required_documents(h, "2024-10-15"):
                seen.add("kakuninsho")
        for want in [("pre", "under"), ("pre", "tokurei"), ("pre", "over"), ("post", "none"),
                     "third_30000", "sibling_counted", "kakuninsho"]:
            self.assertIn(want, seen)


if __name__ == "__main__":
    unittest.main()
