# デジタル庁 spec pages: what they hold and how they fit Tekigō

Research note, 2026-11-30, prompted by yokochi's pointer to
<https://www.digital.go.jp/policies/local_governments/specification#common-features>.
Files were downloaded and read with stdlib only; SHA256 at the end. Nothing here is a `CLAIMS.md` row yet.

## Two different kinds of spec

| | 機能要件 (functional requirements) | データ要件・連携要件 (data + integration requirements) |
|---|---|---|
| Publisher | each ministry (児童手当: こども家庭庁) | デジタル庁 (+ the ministry) |
| Where | ministry pages (what Tekigō uses today, `data/raw/`) | the linked page: 40 businesses, every past version as ZIP |
| Says | **what the system must do**, per 7-digit 機能ID, ◎/○/× | **what data it holds and exchanges**: 基本データリスト, コード一覧, 機能別連携仕様 |
| Checked by | **nobody nationally** (the gap Tekigō fills) | the national 適合確認試験 (lgsys-conformance.digital.go.jp) |

The linked page is mostly the right-hand column. Its `#common-features` anchor lists the data specs of the five
共通機能 (029 申請管理, 031 住登外者宛名番号管理, 032 団体内統合宛名, 036 統合収納管理, 037 統合滞納管理). The
**functional** spec for those common features is on a sibling page,
<https://www.digital.go.jp/policies/local_governments/common-feature-specification>.

## What we found inside (measured)

1. **共通機能 機能要件 第2.8版** (2026-09-30, Excel). Same shape as our 児童手当 workbook: 大項目/中項目/小項目,
   機能名称, 改定種別, **機能ID**, 機能要件, 実装区分, 考え方, 備考, **適合基準日**, plus a 改定履歴 sheet (第1.0版 →
   第2.8版, with 削除 / 新規付番 / 変更なし per ID) and a 見え消し (redline) sheet.
   - **772 機能IDs** across 7 areas: 029 申請管理 30 · 030 庁内データ連携 11 · 031 住登外者宛名 29 · 032 統合宛名 24 ·
     034 EUC 25 · 036 統合収納 421 · 037 統合滞納 232.
   - Difference: no ◎/○/× per municipality type. It uses 実装区分 (実装必須機能 / 標準オプション機能). All 30
     申請管理 IDs are 実装必須, 適合基準日 2026-04-01.
   - `tools/extract_spec.py` does **not** read it as is (different sheet name and columns). It needs an adapter
     like the 児童扶養手当 rehearsal's `docs/rehearsal/extract_adapter.py` (portability gaps, NVM-319).
2. **029 申請管理 is the front door of our intake checker.** 0290001–0290014 cover: download the application
   ZIP from マイナポータル, unzip and store it, map the serial number to the resident 宛名番号, list and search
   applications, view one with attachments, set the status (処理中 / 要再申請 / 完了 / 却下 / 取下げ) and the
   formal-review result, send the application plus review result to the core system, and push status
   changes back to マイナポータル. 項目定義書 第1.3版 defines the data group (029 001, from ぴったりサービス).
3. **児童手当 データ要件・連携要件 第2.6版** (2026-09-30; history 第1.0版 2022-08-31 → 第2.6版, 9 versions on the
   page). It contains 基本データリスト (992 rows), コード一覧 (283 rows), and 機能別連携仕様 Input/Output.
   **The integration rows cite 児童手当 機能IDs**, for example:
   - `0270001` / `0270002` ← 住民記録 (resident info) · `0270005` ← 個人住民税 (tax / income info) ·
     `0270007` ← 国民年金 · `0270017` ← 団体内統合宛名 · `0270335` → アドレス・ベース・レジストリ
   - `0270008`, `0270255`, `0270275`, `0270320`, `0270323`, `0270366` ← **申請管理** (formally reviewed online
     applications: 認定請求, 現況届, 寄附, 転居予約 / 特例転入)

## How it complements Tekigō (ranked)

1. **Same IDs, more evidence (strongest).** The integration spec is keyed to the 機能IDs we already prove. A
   function like `0270005` (income check) only works if the 個人住民税 interface exists, so the prover can add
   a check: *the interfaces a proven ID depends on are mapped too*. That is still functional conformance, the
   part no national tool checks, now linked to the data spec the national tool *does* check.
2. **Real intake flow for the Day demo.** Our synthetic application can follow the 申請管理 shape (マイナポータル
   ZIP → 形式審査 → status → hand-off to 児童手当), and the hold notice `0270203`/`0270204` matches the official
   status 要再申請. Cheap to adopt: field names and statuses only, synthetic data only.
3. **"Which documents does this household owe" gets sharper.** Data the city can fetch internally (住民記録,
   個人住民税 via `0270001`/`0270005`) is a reason the applicant may not need to bring that document.
   **Hypothesis, not verified:** check 施行規則 and the official 添付書類の省略 guidance before it touches
   the oracle or a pitch line.
4. **A second spec family to prove, more revision history to diff.** 772 common-feature IDs × 10 versions,
   and data specs with full history, all official and downloadable. Good for the "every revision" story after
   Dec 5; not needed on the day.

## Not for Dec 5

- Don't widen the demo slice. The plan, oracle and rehearsal are scoped to 児童手当 機能要件 and are merged.
- Don't claim data-format conformance. That is the national tool's job; we only reference it.
- Any number from this note goes into `CLAIMS.md` first (with these files committed and hashed) before it is
  spoken.

## Files read (not committed; `~/.hermes/cache/scratch/dga-inputs/`)

| File | Source | SHA256 |
|---|---|---|
| 共通機能 機能要件 第2.8版 | common-feature-specification page, `20260930_policies_local_governments_common_05.xlsx` | `f2520f5f70a229cb4775c0c7d6fbba7c9fea9378e8d49e216639bf21b1aafae9` |
| 申請管理 項目定義書 第1.3版 | same page, `…_common_06.xlsx` | `1b4e46063e40d4217b5f950ca3b97a517717d5519d9065bdc05853f7590faac2` |
| 027 児童手当 データ要件・連携要件 第2.6版 | specification page, `20260930_policies_local_governments_specification_29.zip` | `2c3adcd0fbce4e818a2bc9e7220a9e62a2cab48b9d873708451be67a4bda822d` |
