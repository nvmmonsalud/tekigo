# Contract: the 申請管理 envelope for the intake checker (TK-2c, Dec 5)

Status: **proposed by the Simulation Engineer (NVM-321); the board freezes it at merge.** Consumer: the 1.1 認定請求受付
work item (`factory/plan.json` key `027-1.1`) that builds `jidou-kit/` on Dec 5.

| What | Where |
|---|---|
| JSON Schema (request = root, response = `$defs/response`) | `data/spec/shinsei_envelope.schema.json` |
| Sample applications, one per oracle intake case | `data/fixtures/applications/I01.json` … `I20.json` |
| Builder for both (`--check` in the gate) | `tools/make_applications.py` |
| Official items and statuses it is built from | `data/spec/shinsei_kanri.json` (`tools/extract_common.py`, sources in `data/SOURCES.md`) |
| Reference result | `oracle.check_application` and `oracle/cases.py` `INTAKE_CASES`, both unchanged |

The schema and the samples are generated. Do not edit them by hand. If this page and the schema disagree, the schema
wins and the disagreement is a finding.

## 1. Why: follow the official flow

On the real path an online 認定請求 never reaches the 児童手当 system directly. It goes through the common
feature **029 申請管理** (共通機能 機能要件 第2.8版, all 30 IDs 実装必須機能, 適合基準日 2026-04-01):

1. マイナポータル (ぴったりサービス) → 申請管理 downloads, unzips and stores the application (`0290001`–`0290003`) and
   maps the serial number to the resident 宛名番号 (`0290004`, manually `0290007`).
2. 申請管理 does the **形式審査** (formal review). Staff record its date and time, set the status, and can write a
   自治体コメント (`0290008`): 「処理中」、「要再申請」、「完了」、「却下」、「取下げ」.
3. 申請管理 hands the application and the review result to the core system (`0290009`, status filter per procedure
   `0290010`). The 児童手当 side receives it as `0270008` (0.1 他システム連携).
4. The 児童手当 system checks the documents (1.1 認定請求受付). If any are missing, it registers a **返戻・保留** with the
   不備書類種別 (`0270203`), prints the 返戻・保留 notice (`0270204` in v1.1, renumbered `0270396` in v2.0), and does not
   approve while a defect remains (`0270217`, 1.2 認定審査).
5. 申請管理 pushes the status and the 自治体コメント back to マイナポータル (`0290011`), and the applicant sees them.

The intake checker is step 4. This envelope gives it the step-3 input shape, and its response gives what step 5
needs.

## 2. Request

```json
{"shinsei": { …申請管理 items… }, "application": {"household": { … }, "submitted": ["ninteiseikyusho", …]}}
```

`application` is today's oracle input, **unchanged** (shape in the `oracle/jidouteate.py` docstring). `shinsei` holds
the 申請管理 data group `029 001` (項目定義書 第1.3版, 「ぴったりサービスから連携される、手続名称や形式審査年月日等の情報」),
keyed by the official item names:

| ID | 項目 | type | 桁数 | 項目定義書 | In this envelope |
|---|---|---|---|---|---|
| `029-00001` | 市区町村コード | X | 6 | 必須 | always `999999` (no such municipality) |
| `029-00002` | 受付番号 | X | 15 | 必須 | `SYN` + 12 digits (`SYN` + 形式審査年月日 + case number) |
| `029-00003` | 最新フラグ | X | 1 | 必須 | `1` (「1：最新である」): only the latest version is checked |
| `029-00004` | 手続コード | X | 54 | 必須 | `SYN-027-NINTEISEIKYU` (synthetic; the workbook sample is a real-looking ぴったりサービス code) |
| `029-00005` | 手続名称 | Ｎ | 80 | 必須 | 「児童手当等の受給資格及び児童手当の額についての認定請求」 (the workbook's own サンプル値) |
| `029-00006` | 手続名称通称 | Ｎ | 80 | 任意 | 「児童手当の認定請求」 (the workbook's own サンプル値) |
| `029-00007` | 宛名番号 | X | 15 | 任意 | `SYN` + 12 digits |
| `029-00008` | 指定都市_行政区等コード | X | 12 | 任意 | omitted: `999999` is not a 指定都市 (if present, it must start with `SYN`) |
| `029-00009` | 形式審査年月日 | DATE | 10 | 任意 | **required here**: the checker's `as_of` (§3) |
| `029-00010` | 形式審査時刻 | TIME | 8 | 任意 | `09:00:00` |
| `029-00011` | 削除フラグ | X | 1 | 必須 | `0` (「0：未削除」): a deleted application is never checked |
| `029-00012` | 操作者ID | X | 10 | 必須 | `SYN-OP-01` |
| `029-00013` | 操作年月日 | DATE | 10 | 必須 | = 形式審査年月日 |
| `029-00014` | 操作時刻 | TIME | 8 | 必須 | `09:00:00` |

Lengths are maximum lengths (`maxLength` = 桁数). Type X is printable half-width ASCII, DATE is `YYYY-MM-DD`, and TIME
is `HH:MM:SS`, as in the workbook's サンプル値. No other key is allowed, in `shinsei` or at the top level.

None of the 14 items is a status. The status exists only in 申請管理's own record (`0290008`), so it appears only in
the response.

## 3. Response and the mapping rule

The response is the oracle's result unchanged, plus two 申請管理 fields:

```json
{"status": "accept" | "hold", "missing": [document type, …],
 "shinsei_status": "完了" | "要再申請", "jichitai_comment": "…"}
```

| Oracle (`check_application`) | `shinsei_status` | `jichitai_comment` | What else the SUT must do |
|---|---|---|---|
| `accept`, `missing: []` | 完了 | `""` | nothing on the 申請管理 side |
| `hold`, `missing: [t, …]` (sorted) | 要再申請 | `不備書類種別: t（label）` per missing type, joined by ` / ` | register `0270203` 返戻・保留 with 不備書類種別 = `missing`; print the notice (`0270204` v1.1 / `0270396` v2.0); no approval (`0270217`) |

`label` is the `label_ja` of that document type in `params/jidouteate_law.json` `required_documents`, in force on
`as_of`. Example (sample `I02`): `不備書類種別: health_insurance_proof（健康保険証利用登録がされたマイナンバーカード、健康保険の資格証明書、年金加入証明書の写しなど）`.

**These are modelling choices, and a reviewer can disagree with them:**

- **accept → 完了.** 完了 can read to the applicant as "approved", but documents being complete is not a 認定. 1.2
  認定審査 still follows. Leaving the status at **処理中** until the 認定 is the main alternative. We chose 完了 because
  `0290010`'s own example (「ステータスが「完了」のみ連携する」) treats 完了 as the "formal review passed" signal.
- **hold → 要再申請.** In the 児童手当 system a 返戻・保留 *holds* the application until the documents arrive
  (`0270203` tracks 提出状況 and 督促年月日). 要再申請 asks the applicant to act, which is what the notice asks too.
  The other way to read it is 処理中 with the comment only, because nothing is rejected.
- **`as_of` = 形式審査年月日.** The checker judges the law in force on the formal-review date. Strictly, the legal date
  is the 請求日 in the application data itself, which is not one of the 14 items. The two are the same day in every
  sample. The 15-day rule (`0270199`, 事由発生日 vs 書類提出日) is not modelled by this envelope.
- **The comment lists document types,** with labels from the cited params. The wording is ours. It is not an official
  notice text.

**Out of scope for Dec 5:** 却下 and 取下げ (the oracle has no rejection or withdrawal outcome), and 処理中 as an output.
Also out of scope: the ZIP download, unzipping and API (`0290001`–`0290003`), 宛名番号 conversion (`0290004`, `0290007`),
the status push itself (`0290011`; we only produce its payload), 指定都市_行政区等コード, and any claim of conformance
to the 申請管理 data spec. Checking that conformance is the national tool's job.

`0270008` (the 児童手当 side of the hand-off) is in 0.1 他システム連携, outside the Dec 5 slice. The envelope stands
in for it. Builders do not cite it: a citation outside the work item is FORBIDDEN_PRESENT.

## 4. Synthetic data only

Every sample is visibly fake, and the schema enforces it. 市区町村コード is the constant `999999`. 受付番号 and 宛名番号
match `^SYN[0-9]{12}$`. 手続コード is `SYN-027-NINTEISEIKYU` and 操作者ID is `SYN-OP-01`. Households carry synthetic
ids (`I01`…) and no names, addresses, My Number or images. The 項目定義書's サンプル値 for codes (for example
`131016`, a real 全国地方公共団体コード) never appear in a sample (`tools/test_envelope.py`). The SYN constraints
belong to this demo contract. A production envelope would drop them, and with them this contract's guarantee
that no real data enters.

## 5. Samples

`tools/make_applications.py` builds one sample per `INTAKE_CASES` entry (`I01`…`I20`: 10 accept, 10 hold), as
`{kind, case, why, request, expected}`. The builder stops if the oracle's result ever differs from the case's
hand-derived expectation. `tools/test_envelope.py` recomputes every expectation from the oracle. It also checks that
regenerating is byte-identical, and that the schema rejects real-looking codes, missing or extra keys, and
inconsistent status pairs.

## 6. What a green gate proves, and what it does not

Green means: the schema is built from the extracted official items, every sample validates, and every sample's
`expected` equals the reference oracle plus the mapping above. It does **not** prove that the oracle's legal model is
right (TK-2 and TK-8 cover that), that any municipality maps statuses this way, or that a real ぴったりサービス export
looks like this.

## Board ruling (2026-11-30, merged at 47dc3e7)

1. **accept → 完了, hold → 要再申請: kept.** 完了 is the status 申請管理 uses to release an application to the core
   system (`0290010`: 「完了」のみ連携する is the configurable default), so 完了 here means *formal review passed and
   handed off*, not *benefit approved*; the card and the voice-over must never say "approved". 要再申請 is the one
   official status that tells the applicant to act, and `0290011` pushes it to マイナポータル with the comment,
   which is the point of the demo. 処理中 stays a valid alternative a city could choose; it is not used on Dec 5.
2. **as_of = 形式審査年月日: kept for Dec 5.** It is the only date among the 14 official items. The legal date is
   the 請求日 inside the application data; moving to it is post-event work, and the demo never shows a case where
   the two dates straddle 2024-10-01.
