# `oracle/`: 児童手当 reference oracle, law parameters and sabotage mutants (TK-2)

```bash
python3 -m unittest discover -s oracle/tests          # 30 tests (1 skips unless app.contracts / TK-1 is importable)
HOME=$(mktemp -d) python3 -m unittest discover -s oracle/tests   # same, offline, empty HOME
python3 oracle/tests/test_mutants.py                  # prints the mutant kill table
```

| File | What |
|---|---|
| `params/jidouteate_law.json` | `LawParams` (ARCHITECTURE §Contracts). Every entry has `source_url` + verbatim `quote` (e-Gov 児童手当法 / 施行令 by revision, こども家庭庁 pages, or a web.archive.org capture of a こども家庭庁 page for pre-reform guidance). Extra keys: `also` (corroborating quotes), `ids` (機能IDs fed), `note`, `retrieved`. |
| `oracle/jidouteate.py` | `monthly_amount`, `explain`, `payment_months`, `required_documents`, `check_application`, `generate_households` (seed 20241001). Pure; reads only the params file. |
| `oracle/cases.py` | 57 amount + 3 payment-month + 17 intake table cases, expectations derived by hand (each has a `why`). |
| `oracle/mutants.py` | 23 named mutants, each an `Oracle` subclass breaking one rule, with the 機能IDs it attacks. |

## Domain (what the oracle answers, and what it refuses)

- Months from **2022-10** onward (the earliest date whose law text this lane read). Earlier dates raise
  `OutOfDomain`; `required_documents` starts at **2023-12-04** (earliest archived guidance read).
- 個人受給資格者 only. Not modelled: 法人 / 施設等受給資格者, 施設入所等児童, 延長者等, 公務員 (who apply at work),
  the months the October 2024 switch-over payment covered, 口座 documents (city discretion), the 現況届.
- Income is given as the claimant's 所得 per year, with 扶養親族等 already counted per the 施行令.

## Conventions a reviewer may want to challenge

1. Month M is judged on its first day; a child counts only if born in an earlier month.
2. 「N歳に達する日」 = the day before the Nth birthday (年齢計算ニ関スル法律 + 民法第143条). The archived
   plain-language page says 「18歳の誕生日後」 instead. That differs for children born on 1 April, and the oracle follows the statute.
3. The 確認書 is required whenever a supported 兄姉等 in the 18–22 window is declared alongside a 児童. The
   guidance does not condition it on there being a 3rd child (case `I16`).

`test_statute_crosscheck.py` checks the per-child model against 第6条 transcribed literally as count formulas,
on 200 generated households × 48 months.
