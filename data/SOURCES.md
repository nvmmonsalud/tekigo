# Sources for `data/raw/`

All files were downloaded 2026-11-28 from こども家庭庁, 標準仕様書（児童手当）: https://www.cfa.go.jp/jichitaijoho_system/jidouteate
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
