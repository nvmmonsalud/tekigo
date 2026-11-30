# Audit: unlogged removals in the 児童手当 function requirements

Verdict: WRONG — of the six claimed v1.1→v2.0 requirement removals, two were already struck through in v1.1 and logged as v1.1 deletions, one was already a blank row with a struck-through ID, and three remain unlogged removals in the supplied PDFs; the separate 0270311 deletion-log/body contradiction is CONFIRMED.

Audited 2026-11-30 against base `cc2310202cf0d7d5147e9bc01b8f83ed9a61aea9`.

## Sources and method

The board supplied these files under `_inputs/tekigo-tk3/` outside the repo. No downloads were performed. `shasum -a 256 -c SHA256SUMS` returned **3 OK**.

| Reference | Official source_url | PDF pages | SHA-256 |
|---|---|---:|---|
| A: v1.1 | [20230523_jichitaijoho_system_jidouteate_03.pdf](https://www.cfa.go.jp/assets/contents/node/basic_page/field_ref_resources/8ad5d599-f903-48c1-9fd8-bed3e14dffeb/7f38ee74/20230523_jichitaijoho_system_jidouteate_03.pdf) | 65 | `93e188a53fe38ca484fc135e2737863951f6573669667b42192f74081077651a` |
| B: v2.0 | [20241105_jichitaijoho_system_jidouteate_21.pdf](https://www.cfa.go.jp/assets/contents/node/basic_page/field_ref_resources/8ad5d599-f903-48c1-9fd8-bed3e14dffeb/801f49fd/20241105_jichitaijoho_system_jidouteate_21.pdf) | 73 | `728bb95ce4e928e36304f041abe172f09879fb291188295e1da7c407c6fe9a86` |
| C: 2026-02 errata | [20260205_jichitaijoho_system_jidouteate_35.pdf](https://www.cfa.go.jp/assets/contents/node/basic_page/field_ref_resources/8ad5d599-f903-48c1-9fd8-bed3e14dffeb/e5e40030/20260205_jichitaijoho_system_jidouteate_35.pdf) | 3 | `2db25c079838d2dbed78bd014697918086213898bd92ff4ca1dd2ca1333e66ce` |

Text was extracted with installed `pypdf 6.14.2` using `PdfReader(...).pages[i].extract_text()`. The runtime HOME hid the installed user site; extraction imported the existing `/Users/nvmmonsalud/Library/Python/3.9/lib/python/site-packages` explicitly. No dependency was installed. Scratch text and rendered pages were written under `TMPDIR=/private/tmp`.

Every page of A, B and C was searched for each seven-digit ID: **141 pages, 7 IDs**. B pp. 1–14 are revision history; B pp. 15–73 are the requirements body. An ID appearing only in history does not establish a retained requirement. Page numbers below are **1-based PDF page indices**, not printed page labels. Quotes preserve extracted characters; `<br>` marks an extraction line break.

Formatting was checked on PDFKit renders of A pp. 6, 18, 43, 46, 63 and B pp. 14, 69. These distinguish struck-through text and empty cells from active requirements.

## Per-ID findings

For a removal, CONFIRMED means an active A requirement is absent from B's body, with no v2.0 deletion entry or explicit replacement explanation found in the supplied PDFs. EXPLAINED means A already shows deletion or an empty struck-through row. These labels do not establish the policy reason for removal.

| 機能ID | Present in A (v1.1)? Page and quote | Present in B (v2.0)? Page and quote | Mentioned in C (errata)? | Explanation found / verdict |
|---|---|---|---|---|
| `0270023` | Yes as **struck-through** ID and requirement, p. 6: `0270023  住⺠記録システムから提供を受ける場合を除き、住所が必要な場合（住登外者の住所を確定` | **History only**, p. 1: `0270023 削除 ー`; no body occurrence, pp. 15–73. | No, pp. 1–3. | B p. 1 places this deletion under **第1.1版 / 令和5年3月31日**, not 第2.0版. A already marks it deleted. **EXPLAINED**. |
| `0270074` | Yes as **struck-through** ID and requirement, p. 18: `⽀給要件児童及び世帯員に関する特記事項情報を登録・修正・削除・照会できること。` | **History only**, p. 2: `0270074 削除 ー`; no body occurrence, pp. 15–73. | Yes as a **帳票ID**, not a 機能ID, p. 3: `34 別紙4_帳票印字項⽬ 30 児童⼿当 帳票ID 0270074 0270063 R8.1.30 誤記を訂正しています。` | B p. 2 records a **v1.1** deletion; A already strikes it through. The errata number belongs to a different ID namespace. **EXPLAINED**. |
| `0270212` | Yes, active, p. 43: `税情報、住⺠記録情報を参照し、所得制限の判定が⾃動でできること。` | No occurrence anywhere, pp. 1–73. In the corresponding section, p. 50 proceeds from `0270398` (formerly `0270211`) to `0270213`. | No, pp. 1–3. | No deletion entry or explicit merge/replacement for this ID found. Related reform wording is quoted below; it does not identify this ID. **CONFIRMED**. |
| `0270227` | Yes, active, p. 46: `⽀給区分の変更があり、市⺠税課税通知書を受け取った⽇の翌⽇から15⽇以内に認定請求を` | No occurrence anywhere, pp. 1–73. The corresponding section, p. 52, proceeds from `0270403` (formerly `0270226`) to `0270404` (formerly `0270228`). | No, pp. 1–3. | No deletion entry or explicit merge/replacement for this ID found. **CONFIRMED**. |
| `0270321` | Yes as a **struck-through ID in a blank requirement row**, p. 63: `0270321`. The requirement and three municipality implementation cells are empty. | **History only**, p. 6: `0270321 変更なし（文言の訂`<br>`正） ー`; no body occurrence, pp. 15–73. | No, pp. 1–3. | B's history refers to v1.1. A already has no requirement text and strikes through the ID; this is not evidence of an active requirement removed in v2.0. No explicit successor identified. **EXPLAINED**. |
| `0270371` | Yes, active, p. 43: `同⼀⽣計配偶者がある場合、扶養親族等の⼈数に加えて、⼿当区分の判定が⾏われること。` | **History only**, p. 5: `0270371 新規付番 ー`, under v1.1. No body occurrence, pp. 15–73; corresponding section p. 50. | No, pp. 1–3. | No v2.0 deletion entry or explicit merge/replacement for this ID found. The historical addition does not explain its disappearance. **CONFIRMED**. |
| `0270311` | Yes, p. 61: `窓⼝払いによる⽀払処理を⾏った場合に、その情報の登録ができること。` | **Yes in body**, p. 69: `訂正 0270311 窓口払いによる支払処理を行った場合に、その情報の登録、修正、削除、照会ができるこ`<br>`と。` Yet history p. 14 says `0270311 削除 ー`. | No, pp. 1–3. | Body p. 69 also says `【第2.0版】誤記訂正` and retains ○ for all three municipality types. No errata resolution found. **CONFIRMED** log/body contradiction. |

## Related wording and explanation limits

B p. 18 has another address requirement, quoted exactly:

> 0270334 住民の住所については住民基本台帳から取得すること。

This is not an explicit `0270023`→`0270334` mapping. The explanation for `0270023` above rests on its existing strike-through and the v1.1 deletion log.

B p. 27 retains `0270073` with the same subject as deleted `0270074`:

> 0270073 支給要件児童及び世帯員に関する特記事項情報を登録・修正・削除・照会できること。

No explicit merge statement connecting these two IDs was found. The v1.1 deletion is independently recorded in B p. 2.

B p. 50 explains a change to `0270398`, whose explicit predecessor is `0270211`:

> 【2.0版】制度改正により、管理項目
> 支給区分を削除
> 【第2.0版】機能ID0270211から変更

These lines do not explicitly explain or map `0270212`, `0270227` or `0270371`. No merger or legal cause for those three removals is established by this audit.

## Verification and coverage

- PDF integrity: **3 checksums matched**; A/B/C page counts measured as **65/73/3**.
- Occurrences measured across complete PDFs: A has all seven IDs; B has five in history and only `0270311` in its requirements body; C has only the unrelated 帳票ID `0270074`.
- Evidence checks: **7/7** expected ID occurrence matrices matched, including the history/body distinction; quoted excerpts were checked against the extracted PDF text. `git diff --check` passed.
- Formatting inspection: `0270023` and `0270074` are already struck through in A; `0270321` has a blank requirement cell and a struck-through ID. `0270212`, `0270227` and `0270371` are active in A. `0270311` is retained in B's body despite B's deletion log.
- Existing repository tests: `TMPDIR=/private/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/private/tmp/tk3-audit-hjgt23of HOME=$(mktemp -d /private/tmp/tk3-empty-home.XXXXXX) python3 -m unittest discover -s tools -p 'test_*.py' -v` — **10 discovered, 9 passed, 1 skipped, 0 failed**. The scratch `sitecustomize.py` disables socket connection and DNS entry points, including in child Python processes.
- Skipped: `test_committed_json_matches_regeneration`, because `openpyxl` is not importable under the empty HOME. Workbook regeneration is **unproven by this run**. Existing count/diff tests passing does not validate active versus struck-through PDF rows.
- Scope: the three supplied PDFs, relevant rendered pages, committed spec JSON and existing tools tests. The xlsx revision/redline formatting was not independently re-audited; no new source downloads, legal-source audit, application/prover gate or cohort run was performed. This checkout has no `docs/contracts/GATES.md`.
