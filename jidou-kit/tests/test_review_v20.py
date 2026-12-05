"""Hand-derived v2.0 review boundaries; no reference implementation imports."""
import unittest

from jidou_kit import review
from tests.test_review import child, codes, make_case


class ReviewBoundariesTest(unittest.TestCase):
    # 機能ID: 0270217
    def test_document_reform_boundary(self):
        """The supported 19-year-old needs a 確認書 starting exactly 2024-10-01.

        Employee proof and nonresident income proof remain necessary on both sides;
        missing each type must prevent approval, even when all warnings are confirmed.
        """
        kids = [child("young", "2015-08-20"),
                child("older", "2005-06-01", supported=True, in_care=False)]
        before = ["health_insurance_proof", "income_certificate", "ninteiseikyusho"]
        for day, start, required in [("2024-09-30", "2024-10", before),
                                     ("2024-10-01", "2024-11", before + ["kakuninsho"])]:
            for missing in [None] + required:
                with self.subTest(day=day, missing=missing):
                    case = make_case(kids, [d for d in required if d != missing], employee=True,
                                     claimed=day, start=start, jan1={"2024": False})
                    expected = {"status": "hold" if missing else "accept",
                                "missing": [missing] if missing else []}
                    self.assertEqual(review.review_documents(case["application"], day), expected)
                    findings = review.examine(case)
                    self.assertEqual(codes(findings, "errors"), [review.E_DOCUMENT] if missing else [])
                    ledger = review.ReviewLedger()
                    ledger.open_review("SYN202410010001", case, day)
                    if missing:
                        with self.assertRaises(review.ReviewError):
                            ledger.decide("SYN202410010001", review.RESULT_APPROVED, day,
                                          proceed=codes(findings, "warnings"))
                        self.assertIsNone(ledger.inquire("SYN202410010001")["審査結果"])
                    else:
                        self.assertEqual(ledger.decide("SYN202410010001", review.RESULT_APPROVED, day)
                                         ["審査結果"], review.RESULT_APPROVED)

    # 機能ID: 0270217
    def test_statutory_age_boundary_on_april_first(self):
        """An April 1 birth reaches 18 on March 31; an April 2 birth stays a 児童 another FY.

        Before FY end neither needs 確認書. After it only the April 1 birth is a
        supported 兄姉等, even without in_care. These witnesses detect cap ±1.
        """
        for birth in ["2007-04-01", "2007-04-02"]:
            for day in ["2024-10-01", "2025-03-31", "2025-04-01"]:
                for supported in [False, True]:
                    with self.subTest(birth=birth, day=day, supported=supported):
                        kids = [child("young", "2015-08-20"),
                                child("boundary", birth, supported=supported, in_care=False)]
                        case = make_case(kids, ["ninteiseikyusho"])
                        needs_proof = birth == "2007-04-01" and day == "2025-04-01" and supported
                        self.assertEqual(review.review_documents(case["application"], day),
                                         {"status": "hold" if needs_proof else "accept",
                                          "missing": ["kakuninsho"] if needs_proof else []})

    # 機能ID: 0270217
    def test_income_warning_abolition_boundary(self):
        """Missing 2023 tax data warns for September, but no income judgment from October.

        Removing the limit does not remove nonresident income-certificate requirements.
        """
        for day, start, warnings in [("2024-08-31", "2024-09", [review.W_TAX]),
                                     ("2024-09-30", "2024-10", []),
                                     ("2024-10-01", "2024-11", [])]:
            case = make_case([child("young", "2015-08-20")], ["ninteiseikyusho"],
                             claimed=day, start=start, income={}, jan1={"2024": False})
            self.assertEqual(review.review_documents(case["application"], day),
                             {"status": "hold", "missing": ["income_certificate"]})
            findings = review.examine(case)
            self.assertEqual(codes(findings, "errors"), [review.E_DOCUMENT])
            self.assertEqual(codes(findings, "warnings"), warnings)
            case["application"]["submitted"].append("income_certificate")
            self.assertEqual(codes(review.examine(case), "warnings"), warnings)

    # 機能ID: 0270217
    def test_income_certificate_year_changes_in_may(self):
        """January-April uses previous January 1; May uses current January 1, in either regime."""
        for year in [2024, 2025]:
            for suffix, missing in [("04-30", ["income_certificate"]), ("05-01", [])]:
                day = "%d-%s" % (year, suffix)
                case = make_case([child("young", "2015-08-20")], ["ninteiseikyusho"],
                                 jan1={str(year - 1): False, str(year): True})
                self.assertEqual(review.review_documents(case["application"], day),
                                 {"status": "hold" if missing else "accept", "missing": missing})


if __name__ == "__main__":
    unittest.main()
