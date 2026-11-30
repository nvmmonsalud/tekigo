"""Hand-derived table cases for the 児童手当 oracle (TK-2). Synthetic households only.

Every `expected` value here was worked out by hand from the quoted law (see `why`), NOT by running the oracle.
The prover (TK-4) can replay the same cases against a system under test.

Birth dates used (FY end = N歳に達する日以後の最初の3月31日; N歳に達する日 = the day before the Nth birthday):
  U3   2023-03-10  under 3 throughout 2024
  U3T  2021-10-20  reaches 3 on 2024-10-19: 15,000 rate through Oct 2024, 3歳以上 from Nov 2024
  U3F  2021-10-01  born on the 1st: reaches 3 on 2024-09-30, so 3歳以上 already in Oct 2024
  P1   2017-05-10  primary school (FY end of 12 = 2030-03-31)
  P2   2015-08-20  primary school
  J1   2010-07-01  lower secondary in 2024 (FY end of 12 = 2023-03-31, of 15 = 2026-03-31)
  H1   2008-06-10  upper secondary in 2024 (FY end of 15 = 2024-03-31, of 18 = 2027-03-31)
  H3   2006-06-10  upper secondary, age 18 in Oct 2024 (FY end of 18 = 2025-03-31)
  H3A1 2006-04-01  reaches 18 on 2024-03-31: no longer a 児童 from Apr 2024, a 兄姉等 aged 18
  H3A2 2006-04-02  reaches 18 on 2024-04-01: still a 児童 until 2025-03-31
  S19  2005-06-10  兄姉等 aged 19 (FY end of 18 = 2024-03-31, of 22 = 2028-03-31)
  S22  2002-06-10  兄姉等 aged 22, FY end of 22 = 2025-03-31: counts in Oct 2024
  S23  2001-06-10  aged 23, FY end of 22 = 2024-03-31: does not count
  S22A1 2002-04-01 aged 22 but reaches 22 on 2024-03-31: FY end of 22 = 2024-03-31, does not count
  S22A2 2002-04-02 aged 22, reaches 22 on 2024-04-01: FY end of 22 = 2025-03-31, counts
"""

U3, U3T, U3F = "2023-03-10", "2021-10-20", "2021-10-01"
P1, P2, J1 = "2017-05-10", "2015-08-20", "2010-07-01"
H1, H3, H3A1, H3A2 = "2008-06-10", "2006-06-10", "2006-04-01", "2006-04-02"
S19, S22, S23, S22A1, S22A2 = "2005-06-10", "2002-06-10", "2001-06-10", "2002-04-01", "2002-04-02"

PRE, POST = "2024-09-15", "2024-10-15"
LOW = {str(y): 3_000_000 for y in range(2020, 2027)}


def lim(dep, elderly=0, base=6_220_000):
    return base + 380_000 * (dep - elderly) + 440_000 * elderly


def upper(dep, elderly=0):
    return lim(dep, elderly, base=8_580_000)


def hh(hid, *kids, income=None, dependents=None, elderly=0, employee=False, jan1=None):
    """kids: birth date, or (birth date, {"supported": True, "in_care": False, ...})."""
    children = []
    for i, k in enumerate(kids, 1):
        b, extra = (k, {}) if isinstance(k, str) else k
        children.append(dict({"id": f"c{i}", "birth_date": b}, **extra))
    return {"id": hid, "children": children, "income": dict(income or LOW),
            "dependents": len(children) if dependents is None else dependents, "elderly_dependents": elderly,
            "claimant": {"employee": employee, "jan1_resident_here": dict(jan1 or {})}}


SUP = {"supported": True}

AMOUNT_CASES = [
    # --- one child, either side of the reform
    dict(id="A01", as_of=PRE, household=hh("A01", U3), expected=15000, why="pre: under 3"),
    dict(id="A02", as_of=POST, household=hh("A02", U3), expected=15000, why="post: under 3"),
    dict(id="A03", as_of=PRE, household=hh("A03", P1), expected=10000, why="pre: primary, 1st"),
    dict(id="A04", as_of=POST, household=hh("A04", P1), expected=10000, why="post: 3+, 1st"),
    dict(id="A05", as_of=PRE, household=hh("A05", J1), expected=10000, why="pre: lower secondary"),
    dict(id="A06", as_of=POST, household=hh("A06", J1), expected=10000, why="post: 3+"),
    dict(id="A07", as_of=PRE, household=hh("A07", H1), expected=0, why="pre: upper secondary only, not 支給要件"),
    dict(id="A08", as_of=POST, household=hh("A08", H1), expected=10000, why="post: upper secondary paid"),
    dict(id="A09", as_of="2024-09-30", household=hh("A09", H1), expected=0, why="last pre-reform day"),
    dict(id="A10", as_of="2024-10-01", household=hh("A10", H1), expected=10000, why="first post-reform day"),
    # --- age 15/18 boundaries and order
    dict(id="A11", as_of=PRE, household=hh("A11", H1, P1), expected=10000, why="pre: H1 counted 1st (0), P1 2nd"),
    dict(id="A12", as_of=POST, household=hh("A12", H1, P1), expected=20000, why="post: 10,000 + 10,000"),
    dict(id="A13", as_of=PRE, household=hh("A13", H3, H1, P1), expected=15000,
         why="pre: P1 is 3rd among 児童 (to 18), primary 3rd child 15,000"),
    dict(id="A14", as_of=POST, household=hh("A14", H3, H1, P1), expected=50000, why="post: 10,000+10,000+30,000"),
    dict(id="A15", as_of=POST, household=hh("A15", H3), expected=10000, why="post: age 18, still a 児童 to FY end"),
    dict(id="A16", as_of=POST, household=hh("A16", S19), expected=0, why="post: age 19 alone, not a 児童"),
    dict(id="A17", as_of=POST, household=hh("A17", H3A1), expected=0,
         why="post: born 1 April, FY end of 18 = 2024-03-31, no longer a 児童"),
    dict(id="A18", as_of=POST, household=hh("A18", H3A2), expected=10000,
         why="post: born 2 April, FY end of 18 = 2025-03-31, still a 児童"),
    # --- the 22-year older-sibling rule
    dict(id="A19", as_of=PRE, household=hh("A19", (S19, SUP), H1, P1), expected=10000,
         why="pre: older siblings never count; H1 1st, P1 2nd"),
    dict(id="A20", as_of=POST, household=hh("A20", (S19, SUP), H1, P1), expected=40000,
         why="post: S19 supported counts 1st; H1 2nd 10,000; P1 3rd 30,000"),
    dict(id="A21", as_of=POST, household=hh("A21", S19, H1, P1), expected=20000,
         why="post: S19 not supported, not counted"),
    dict(id="A22", as_of=POST, household=hh("A22", (S22, SUP), H1, P1), expected=40000,
         why="post: S22 within FY end of 22 (2025-03-31)"),
    dict(id="A23", as_of=POST, household=hh("A23", (S23, SUP), H1, P1), expected=20000,
         why="post: S23 past FY end of 22"),
    dict(id="A24", as_of=POST, household=hh("A24", (S22A1, SUP), H1, P1), expected=20000,
         why="post: born 1 April, FY end of 22 = 2024-03-31, not counted"),
    dict(id="A25", as_of=POST, household=hh("A25", (S22A2, SUP), H1, P1), expected=40000,
         why="post: born 2 April, FY end of 22 = 2025-03-31, counted"),
    dict(id="A26", as_of=POST, household=hh("A26", (H3A1, SUP), H1, P1), expected=40000,
         why="post: 18-year-old 兄姉等 (born 1 April) supported, counted 1st"),
    dict(id="A27", as_of=POST, household=hh("A27", (S22, SUP), H3, P1, U3), expected=70000,
         why="post: S22 1st; H3 10,000; P1 3rd 30,000; U3 4th 30,000"),
    dict(id="A28", as_of=POST, household=hh("A28", (S22, SUP), (S19, SUP), U3), expected=30000,
         why="post: U3 is 3rd: 30,000"),
    dict(id="A29", as_of=PRE, household=hh("A29", (S22, SUP), (S19, SUP), U3), expected=15000,
         why="pre: siblings ignored; U3 1st 15,000"),
    dict(id="A30", as_of=POST, household=hh("A30", (S19, SUP)), expected=0, why="post: sibling but no 児童"),
    dict(id="A31", as_of="2025-04-15", household=hh("A31", (S22, SUP), H1, P1), expected=20000,
         why="post: S22 passed FY end of 22 on 2025-03-31 (額改定, 0270412)"),
    dict(id="A32", as_of="2025-03-15", household=hh("A32", (S22, SUP), H1, P1), expected=40000,
         why="post: March 2025 is the last month S22 counts"),
    dict(id="A33", as_of="2028-03-15", household=hh("A33", (S19, SUP), (H1, SUP), P1), expected=30000,
         why="post, March 2028: S19 (FY end of 22 = 2028-03-31) 1st; H1 past FY end of 18 (2027-03-31), a supported "
             "兄姉等 now, 2nd and not paid; P1 3rd: 30,000"),
    # --- three children under the old 3rd-child rule (0270238)
    dict(id="A34", as_of=PRE, household=hh("A34", P2, P1, U3), expected=35000, why="pre: 10,000+10,000+15,000"),
    dict(id="A35", as_of=POST, household=hh("A35", P2, P1, U3), expected=50000, why="post: 10,000+10,000+30,000"),
    dict(id="A36", as_of=PRE, household=hh("A36", J1, P2, P1), expected=35000,
         why="pre: J1 10,000, P2 10,000, P1 3rd primary 15,000"),
    dict(id="A37", as_of=PRE, household=hh("A37", J1, P1, "2016-01-05", "2016-01-05"), expected=10000 + 10000 + 15000 + 15000,
         why="pre: twins born 2016-01-05 are 3rd and 4th, both primary: 15,000 each"),
    # --- ages 2/3
    dict(id="A38", as_of=PRE, household=hh("A38", U3T), expected=15000, why="Sep 2024: under 3"),
    dict(id="A39", as_of=POST, household=hh("A39", U3T), expected=15000, why="Oct 2024: reaches 3 on 10-19, still under-3 rate"),
    dict(id="A40", as_of="2024-11-10", household=hh("A40", U3T), expected=10000, why="Nov 2024: 3歳以上"),
    dict(id="A41", as_of=PRE, household=hh("A41", U3F), expected=15000, why="born on the 1st: reaches 3 on 09-30"),
    dict(id="A42", as_of=POST, household=hh("A42", U3F), expected=10000,
         why="born on the 1st: 3歳以上 in its birthday month (第6条 月の初日)"),
    dict(id="A43", as_of=PRE, household=hh("A43", P2, P1, U3T), expected=35000, why="pre: U3T 3rd, under 3: 15,000"),
    dict(id="A44", as_of="2024-11-10", household=hh("A44", P2, P1, U3T), expected=50000, why="post: U3T 3rd: 30,000"),
    # --- income limit (pre only), 扶養親族等 = 2
    dict(id="A45", as_of=PRE, household=hh("A45", J1, P1, income={"2023": lim(2) - 1}), expected=20000,
         why="pre: one yen under the limit"),
    dict(id="A46", as_of=PRE, household=hh("A46", J1, P1, income={"2023": lim(2)}), expected=10000,
         why="pre: at the limit (以上 → not paid): 特例給付 5,000 × 2"),
    dict(id="A47", as_of=PRE, household=hh("A47", J1, P1, income={"2023": upper(2) - 1}), expected=10000,
         why="pre: just under the upper limit: 特例給付"),
    dict(id="A48", as_of=PRE, household=hh("A48", J1, P1, income={"2023": upper(2)}), expected=0,
         why="pre: at the upper limit: nothing"),
    dict(id="A49", as_of=POST, household=hh("A49", J1, P1, income={"2023": upper(2)}), expected=20000,
         why="post: income limit abolished"),
    dict(id="A50", as_of=PRE, household=hh("A50", J1, P1, income={"2023": 7_000_000}, elderly=1), expected=20000,
         why="pre: limit 6,220,000 + 380,000 + 440,000 = 7,040,000 > 7,000,000"),
    dict(id="A51", as_of="2024-05-15", household=hh("A51", P1, income={"2022": 3_000_000, "2023": 9_500_000}, dependents=0),
         expected=10000, why="May uses 前々年 (2022): under the limit"),
    dict(id="A52", as_of="2024-06-15", household=hh("A52", P1, income={"2022": 3_000_000, "2023": 9_500_000}, dependents=0),
         expected=0, why="June uses 前年 (2023): over the upper limit 8,580,000"),
    dict(id="A53", as_of=PRE, household=hh("A53", H1, J1, P1, income={"2023": upper(3) - 1}), expected=10000,
         why="pre: 特例給付 5,000 × 2 中学校修了前 (H1 not paid)"),
    # --- care, births
    dict(id="A54", as_of=POST, household=hh("A54", H1, (P1, {"in_care": False})), expected=10000,
         why="P1 not in care: neither paid nor counted"),
    dict(id="A55", as_of=POST, household=hh("A55", P1, "2024-10-03"), expected=10000, why="born this month: not yet"),
    dict(id="A56", as_of="2024-11-15", household=hh("A56", P1, "2024-10-03"), expected=25000, why="next month: 15,000 added"),
    dict(id="A57", as_of=POST, household=hh("A57", P2, "2020-01-05", "2020-01-05"), expected=50000,
         why="post: twins 2nd and 3rd: 10,000 + 30,000"),
    dict(id="A58", as_of=POST, household=hh("B", (S19, {"supported": True, "in_care": False}), H1, P1), expected=40000,
         why="F8: 法6条2項2号 / 規則1条の3の2第2項: supported covers 監護相当 and 生計費負担; "
             "a 兄姉等 need not meet the separate 児童 in_care condition. S19 counts, unpaid; H1 10,000 + P1 30,000"),
    dict(id="A59", as_of=POST, household=hh("A59", (S19, {"supported": False, "in_care": False}), H1, P1), expected=20000,
         why="F8 control: without 監護相当・生計費負担 the 兄姉等 does not count; two payable children at 10,000"),
    dict(id="A60", as_of=POST, household=hh("A60", (S19, SUP), (H1, {"supported": True, "in_care": False}), P1), expected=10000,
         why="F8 control: supported does not replace in_care for a 児童; H1 neither counts nor is paid; P1 is 2nd"),
    dict(id="A61", as_of=PRE, household=hh("A61", (S19, {"supported": True, "in_care": False}), H1, P1), expected=10000,
         why="F8 control before reform: S19 does not count; H1 counts but is unpaid; P1 is 2nd at 10,000"),
    dict(id="A62", as_of=POST, household=hh("A62", (S22, {"supported": True, "in_care": False}), H1, P1), expected=40000,
         why="F8 at age 22: supported 兄姉等 still within FY cap counts without in_care; 10,000 + 30,000"),
]

PAYMENT_CASES = [
    dict(id="M01", as_of="2024-09-15", expected=[2, 6, 10]),
    dict(id="M02", as_of="2024-10-15", expected=[2, 4, 6, 8, 10, 12]),
    dict(id="M03", as_of="2023-02-01", expected=[2, 6, 10]),
]

R = "ninteiseikyusho"
H = "health_insurance_proof"
I = "income_certificate"
K = "kakuninsho"


def app(hid, as_of, submitted, *kids, employee=False, jan1=None):
    return dict(id=hid, as_of=as_of, application={"household": hh(hid, *kids, employee=employee, jan1=jan1),
                                                  "submitted": list(submitted)})


INTAKE_CASES = [
    dict(app("I01", POST, [R, H], H1, P1, employee=True), required=[H, R], expected={"status": "accept", "missing": []},
         why="employee: 認定請求書 + health-insurance document"),
    dict(app("I02", POST, [R], H1, P1, employee=True), required=[H, R], expected={"status": "hold", "missing": [H]},
         why="employee without the health-insurance document: 返戻・保留 (0270203)"),
    dict(app("I03", POST, [R], (S19, SUP), H1, P1), required=[K, R], expected={"status": "hold", "missing": [K]},
         why="post: counted 19-year-old sibling needs the 確認書 (0270410)"),
    dict(app("I04", POST, [R, K], (S19, SUP), H1, P1), required=[K, R], expected={"status": "accept", "missing": []},
         why="post: 確認書 attached"),
    dict(app("I05", PRE, [R], (S19, SUP), H1, P1), required=[R], expected={"status": "accept", "missing": []},
         why="pre: no 確認書 before 2024-10-01"),
    dict(app("I06", "2024-09-30", [R], (S19, SUP), H1, P1), required=[R], expected={"status": "accept", "missing": []},
         why="last pre-reform day"),
    dict(app("I07", "2024-10-01", [R], (S19, SUP), H1, P1), required=[K, R], expected={"status": "hold", "missing": [K]},
         why="first post-reform day"),
    dict(app("I08", POST, [R], (S22, SUP), H1, P1), required=[K, R], expected={"status": "hold", "missing": [K]},
         why="post: counted 22-year-old sibling"),
    dict(app("I09", POST, [R], S19, H1, P1), required=[R], expected={"status": "accept", "missing": []},
         why="post: sibling not supported, not counted, no 確認書"),
    dict(app("I10", POST, [R], (H3A1, SUP), H1, P1), required=[K, R], expected={"status": "hold", "missing": [K]},
         why="post: 18-year-old sibling past the FY end of 18 counts"),
    dict(app("I11", POST, [R], (S23, SUP), H1, P1), required=[R], expected={"status": "accept", "missing": []},
         why="post: 23-year-old, past FY end of 22"),
    dict(app("I12", "2025-02-10", [R], P1, jan1={"2024": False, "2025": True}), required=[I, R],
         expected={"status": "hold", "missing": [I]}, why="February: judged on 1 Jan of the previous year (2024)"),
    dict(app("I13", "2025-06-10", [R], P1, jan1={"2024": False, "2025": True}), required=[R],
         expected={"status": "accept", "missing": []}, why="June: judged on 1 Jan 2025, resident"),
    dict(app("I14", "2024-06-15", [R], P1, jan1={"2024": False}), required=[I, R],
         expected={"status": "hold", "missing": [I]}, why="pre: income certificate rule applies too"),
    dict(app("I15", POST, [], (S19, SUP), H1, P1, employee=True, jan1={"2024": False}), required=[H, I, K, R],
         expected={"status": "hold", "missing": [H, I, K, R]}, why="everything missing, sorted"),
    dict(app("I16", POST, [R], (S19, SUP), U3), required=[K, R], expected={"status": "hold", "missing": [K]},
         why="post: the guidance asks for the 確認書 from anyone supporting a 兄姉等; it does not require a 3rd child"),
    dict(app("I17", POST, [R, H, "bank_account"], P1, employee=True), required=[H, R],
         expected={"status": "accept", "missing": []}, why="extra documents are ignored"),
    dict(app("I18", POST, [R], (S19, {"supported": True, "in_care": False}), H1, P1), required=[K, R],
         expected={"status": "hold", "missing": [K]},
         why="F8: supported 兄姉等 counts independently of in_care, so CFA guidance requires the 確認書"),
    dict(app("I19", POST, [R], (S19, {"supported": False, "in_care": False}), H1, P1), required=[R],
         expected={"status": "accept", "missing": []}, why="F8 control: unsupported 兄姉等 needs no 確認書"),
    dict(app("I20", POST, [R], (H3, {"supported": True, "in_care": False}), P1), required=[R],
         expected={"status": "accept", "missing": []},
         why="F8 age-boundary control: still a 児童 through FY end of 18, not a 兄姉等; supported alone requires no 確認書"),
]
