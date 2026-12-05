# Sources for `data/raw/`

The child allowance workbooks in the table below were downloaded 2026-11-28 from こども家庭庁, 標準仕様書（児童手当）: https://www.cfa.go.jp/jichitaijoho_system/jidouteate
Base URL: `https://www.cfa.go.jp/assets/contents/node/basic_page/field_ref_resources/8ad5d599-f903-48c1-9fd8-bed3e14dffeb/`

| Local file | Upstream path | Sheet title |
|---|---|---|
| `jidouteate_kinou_v1.0.xlsx` | `fef899ff/20231204_jichitaijoho_system_jidouteate_13.xlsx` | 児童手当システム_機能要件（第1.0版） |
| `jidouteate_kinou_v1.1.xlsx` | `6d6917b3/20230523_jichitaijoho_system_jidouteate_04.xlsx` | 児童手当システム_機能要件（第1.1版） |
| `jidouteate_kinou_v2.0.xlsx` | `c6e1a39e/20241105_jichitaijoho_system_jidouteate_28.xlsx` (溶け込み, merged) | …（第2.0版案） + 改定履歴シート |
| `jidouteate_kinou_v2.0_redline.xlsx` | `97ff1643/20241105_jichitaijoho_system_jidouteate_29.xlsx` (見え消し, redline) | …（第2.0版） |
| `jidouteate_kinou_v2.0_errata-2026-02.xlsx` | `20260205_jidouteate_function.xlsx` from the same page (正誤表 set, 2026-02) | …（第2.0版案） |

Checksums: `SHA256SUMS`. The upstream date prefix is the publication date, not the version date. The version dates
come from the 改定履歴シート: v1.0 2022-08-31, v1.1 2023-03-31, v2.0 2024-10-31.

Law amounts (Oct 2024 reform): https://www.cfa.go.jp/policies/kokoseido/jidouteate/mottoouen
Conformance duty: デジタル庁「標準仕様書と適合確認に関する考え方」(2023-10-27) and 標準化基本方針 (2024-12) §5.1.4.
The national tool excludes functional conformance: データ要件・連携要件の標準の適合確認試験実施手順書 第4.1版 (2025-12).

## Child allowance business flows

[Appendix 1, 機能フロー及びツリー図](raw/workflow/20241105_jichitaijoho_system_jidouteate_20.pdf)
is the 14-page PDF supplied for the workflow review. Page 1 contains the function tree,
page 2 shows the 新規認定 flow, and page 3 gives its accompanying notes.
The original filename and bytes are preserved. To verify the file, run
`(cd data/raw/workflow && shasum -a 256 -c SHA256SUMS)` from the repository root.

## Second-business rehearsal (downloaded 2026-11-30)

Official landing page: https://www.cfa.go.jp/policies/jyouhouseisaku/jifute

| Local file | Upstream URL | Sheet title |
|---|---|---|
| `rehearsal/jidoufuyouteate_kinou_v4.0.xlsx` | https://www.cfa.go.jp/assets/contents/node/basic_page/field_ref_resources/db9028c1-0468-4681-9707-25aa3068793b/c2002408/20260827_policies_jyouhouseisaku_jifute_107.xlsx | `児童扶養手当システム`, 機能要件【第4.0版】 |

SHA256: `85d9677d00685255cd217e1852456d66c07988df4352812054a5acf83d77d1dc`
(`data/raw/rehearsal/SHA256SUMS`); 165,160 bytes. Revision sheet `【R8.8改定】改定履歴`,
cell C4: 2026-08-31 (release date; not a blanket requirement effective date).
The original download is unchanged. The rehearsal-only extraction adapter, continuation-row and
municipality limits, and the ten-ID intake slice are documented in `docs/REHEARSAL.md`.

## 共通機能 029 申請管理 (TK-2c, the intake checker's front door)

Official page: デジタル庁, 地方公共団体の基幹業務システムの共通機能に関する標準仕様書,
https://www.digital.go.jp/policies/local_governments/common-feature-specification . Both files were downloaded by the
board (2026-11-30) into the sandbox inputs, then copied byte-for-byte here. The upstream file names below are the ones
the page links. Checksums: `SHA256SUMS`.

| Local file | Upstream file | Version | Published | Sheets read |
|---|---|---|---|---|
| `kyoutsuu_kinou_v2.8.xlsx` | `20260930_policies_local_governments_common_05.xlsx` | 共通機能 機能要件 第2.8版 | 2026-09-30 (改定履歴シート 改定日 for 第2.8版, Excel serial 46295) | `共通機能` (rows 0290001–0290030), `改定履歴シート` |
| `shinsei_kanri_koumoku_v1.3.xlsx` | `20260930_policies_local_governments_common_06.xlsx` | 申請管理 項目定義書 第1.3版 | 2026-09-30 (upstream date prefix; the workbook has no revision sheet) | `項目定義書（申請管理）` (029-00001…00014), `グループ構成表` |

`tools/extract_common.py` (stdlib only) turns them into `data/spec/shinsei_kanri.json`. The 029 rows carry 適合基準日
2026-04-01 (Excel serial 46113). The 項目定義書's サンプル値 column holds real-looking codes (for example 市区町村コード
`131016`). They are kept verbatim in the extracted JSON as part of the official text, and they never reach a synthetic
application (`tools/test_envelope.py`).
