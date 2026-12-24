# Tekigō: Potential customers and pilot proposal / 想定顧客と実証提案

English | [日本語](#日本語)

The organizations below are discovery targets, not confirmed customers, partners, or endorsers. The product links and municipal records establish relevance, not interest or budget.

## English

### Start with the vendor

Pitch the product or engineering lead responsible for a municipal child allowance release. The likely champion is the QA or release lead who assembles review evidence and decides what to rerun after a spec change. The likely buyer is the vendor lead who controls QA or release budget; confirm that in discovery. Invite a municipal child allowance officer or systems lead to judge whether the evidence is usable for acceptance review. A municipality could buy later, but the first pilot is easier with a vendor that can provide a test build and run it again.

### Who to pitch first

| Priority | Organization | Why and what to ask for |
| --- | --- | --- |
| 1 | Gcom Holdings / Gyosei System Kyushu (Acrocity) | First choice. Its [Acrocity product lineup][acrocity] includes child allowance; [Kitsuki City's privacy impact assessment][kitsuki] names Acrocity in that business area. Use the [vendor inquiry form][gcom-contact] to request an introduction to the Acrocity child allowance QA or release lead. Ask whether a municipal reviewer could join the pilot. |
| 2 | Hitachi Systems (ADWORLD) | Second vendor prospect. [Kure City's core systems inventory][kure] provides a concrete ADWORLD child allowance reference. Ask the ADWORLD child allowance product team to compare a Tekigō evidence report with its current release and acceptance-review materials. |
| 3 | RKKCS | Explore as a potential integration partner or competitor, not the default first buyer. Its [Rules as Code announcement][rkkcs] describes detecting specification revisions and turning requirements into rules. Ask whether implementation-level evidence for a specific build and revision would fill a gap; the announcement does not establish that gap. |
| Partner | SHIFT / GovTech Tokyo | Explore [SHIFT][shift] as a QA delivery partner, and [GovTech Tokyo][govtech] as a route to municipal discovery and introductions, not as assumed buyers. |

The Digital Agency's standard conformance test is a separate reference point: its [manual scope, cited in the claims ledger](../CLAIMS.md), excludes functional conformance. Position Tekigō as supplying functional test evidence for review, not replacing that test or claiming government approval.

### Offer one small pilot

**Pitch:** “When the child allowance standard changes, can you show which 機能IDs need fresh evidence, which tests ran on the new build, and what's still unverified? Let's compare Tekigō with your current review on one revision.”

1. Use one agreed workflow and real revision (for example, child allowance v1.1 → v2.0), one vendor test build, and synthetic cases only. Agree on in-scope 機能IDs and expected outcomes with the vendor and reviewer before running. Use approved test artifacts or run in the vendor's environment; no resident data or production-system access. Execution currently needs a Python build or an agreed adapter; confirm which applies before scoping.
2. Deliver a table linking each scoped ID to the applicable spec version, build, test outcome, and supporting evidence. Flag stale or unverified evidence explicitly and record what was rerun. Distinguish spec changes from implementation changes that invalidate prior evidence.
3. Compare against the current review process on the same scope: reviewer time, agreement on flagged discrepancies and evidence gaps (including false positives and known misses), and whether the reviewer can trace a finding back to its test. Record who signs off, who owns budget, and whether the team would use it on the next release. Agree on the success threshold up front; discuss a paid repeat only if the review team finds it useful.

Bring a small demo: **requirement ID → executable test evidence → what must be rechecked on revision**. Identify demo fixtures and synthetic cases as such. Results only cover the tested build, agreed scope, and cases; the pilot provides evidence for review, not a certification, a legal opinion, or blanket compliance.

## 日本語

[English](#english)

以下はヒアリング候補であり、顧客・提携先として確定しているわけではありません。製品情報や自治体の公開資料は接点を示すもので、導入意向や予算を裏付けるものではありません。

### まずはベンダーに提案する

最初の提案先は、自治体向け児童手当システムの製品・開発責任者です。現場での推進役としては、レビュー資料を取りまとめ、標準仕様の改定時に再検証の範囲を決める品質保証（QA）・リリース担当者を想定します。予算を持つのはベンダー側のQA・リリース部門の責任者と見込みますが、初回のヒアリングで確認します。自治体の児童手当担当者や情報システム担当者にも参加してもらい、検収時に使える資料かを評価します。自治体への直接提案も将来の選択肢ですが、まずは検証環境を用意でき、次のリリースでも試せるベンダーから始めます。

### 優先提案先

| 優先度 | 提案先 | 選定理由と打診内容 |
| --- | --- | --- |
| 1 | Gcomホールディングス／行政システム九州（Acrocity） | 第一候補。[Acrocityの製品一覧][acrocity]に児童手当があり、[杵築市の特定個人情報保護評価書][kitsuki]にも同業務でAcrocityの記載があります。[問い合わせ窓口][gcom-contact]から、児童手当のQA・リリース責任者への取り次ぎを依頼し、自治体側の確認担当者が実証に参加できるか聞きます。 |
| 2 | 日立システムズ（ADWORLD） | 第二候補。[呉市の基幹システム一覧][kure]でADWORLDの児童手当業務との接点が確認できます。児童手当の製品チームに、Tekigōの検証レポートを既存のリリース・検収資料と比較してもらいます。 |
| 3 | RKKCS | 初回の販売先というより、連携先または競合候補です。[Rules as Codeの発表][rkkcs]では、仕様改定の検知と要件のルール化に取り組んでいます。特定のビルドと仕様の版に対する機能別のテスト証跡に補完余地があるかを聞きます。公開情報だけでは、その余地があるかは判断できません。 |
| 連携候補 | SHIFT／GovTech東京 | [SHIFT][shift]はQA支援の協業先、[GovTech東京][govtech]は自治体へのヒアリングや紹介の相談先として検討します。いずれも購入を前提としません。 |

デジタル庁の適合確認試験とは役割が異なります。[試験手順書の対象範囲（根拠資料一覧に記載）](../CLAIMS.md)では、機能標準化基準への適合性の確認は対象外です。Tekigōは機能面の確認に使うテスト証跡を提供するものであり、既存の試験に代わるものでも、国の承認を示すものでもありません。

### 小規模な実証を提案する

**提案トーク：**「児童手当の標準仕様が改定されたとき、どの機能IDで証跡の取り直しが必要か、新しいビルドで何をテストしたか、何が未検証かを示せますか。まずは改定1件で、現行の確認手順とTekigōを比べてみませんか。」

1. 実際の仕様改定1件（例：児童手当 v1.1 → v2.0）、業務フロー1つ、ベンダーの検証用ビルド1つに絞ります。ベンダーと確認担当者で対象の機能IDと期待結果を事前に合意します。使用を認められた検証用の成果物を使うか、ベンダー環境で実施します。テストは架空データのみとし、住民データや本番環境にはアクセスしません。現在、テストを実行できるのはPythonのビルド、または事前に合意したアダプターを使う場合に限られるため、どちらに当たるかを対象範囲の決定前に確認します。
2. 対象の機能IDごとに、仕様の版・ビルド・テスト結果・証跡を対応づけた一覧を提出します。無効になった証跡や未検証の項目を明示し、再実行したテストを記録します。仕様改定による影響と、実装変更で従来の証跡が無効になる場合を区別します。
3. 同じ対象範囲で現行手順と比較し、確認にかかった時間、指摘した不一致や証跡不足についての判断の一致度（誤検知や把握できた見逃しを含む）、指摘事項からテストまでさかのぼれるかを評価します。承認者、予算責任者、次のリリースでも使う意向を確認します。成功基準は事前に合意し、有用と判断された場合に限り、次回の有償実施を相談します。

デモでは、**機能ID → 実行したテストの証跡 → 改定時の再確認対象**を見せます。デモ用の素材や架空のケースにはその旨を明記します。結果が示すのは対象ビルド・合意した範囲・実施したケースでの検証結果に限られ、認証や法的判断、システム全体の適合を保証するものではありません。

[acrocity]: https://www.gyoseiq.co.jp/product/product-list
[kitsuki]: https://www.city.kitsuki.lg.jp/material/files/group/3/R7_15_2.pdf#page=2
[gcom-contact]: https://www.gyoseiq.co.jp/info
[kure]: https://www.city.kure.lg.jp/uploaded/attachment/110477.pdf#page=1
[rkkcs]: https://prtimes.jp/main/html/rd/p/000000079.000146781.html
[shift]: https://www.shiftinc.jp/
[govtech]: https://www.govtechtokyo.or.jp/
