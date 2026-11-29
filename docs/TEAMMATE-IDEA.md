# Teammate idea: benefit-application checker for city offices (checked 2026-11-28)

**Verdict: don't build it on its own. Make it the product the factory builds on Dec 5.** As a standalone product it is
already shipping. As the module Tekigō builds and proves, it is the strongest "What" we have.

## 1. As a standalone product: taken [V]
| Who | What | Source |
|---|---|---|
| トヨクモクラウドコネクト「申請補助AI」 (GA 2026-01) | Pre-review of 給付金/補助金 applications: required documents present, ID/bank docs match the form, automatic request for missing items. Suē-machi pilot: 97%+ judged correct. **Priced per check item: 初期 25万円/項目 + 10万円/月** | toyokumo-connect.com/news/20260106-application-assistance-ai · kintone-sol.cybozu.co.jp/integrate/toyokumo-connect003.html |
| デジタル庁 給付支援サービス | Automatic matching of applications against the eligible-person list | services.digital.go.jp/benefits |
| ジンベイ GenApp 窓口申請・給付受付管理 | Reads forms + attachments, flags income/household mismatches and missing documents, drafts 補正 notices | jinbay.co.jp/genapp/products/counter-application |
| Adsur 文書審査支援 | 97.4% accuracy, 72% time cut (education-benefit PoC) | adsur.jp |
| US: Nava DocumentAI (Maryland), Mississippi Document Coach, Hyperscience Hypercell for SNAP | Same job for SNAP/Medicaid under H.R. 1 | caseworker.navapbc.com · ai-hub.centerforcivicfutures.org |

## 2. Why it fits anyway: the spec already defines the checker [V, from `data/spec/v2.0.json`]
- **95 of the 406 児童手当 IDs** sit in intake and review sections (認定請求受付 24, 現況届 32 across 5.1–5.6, 認定審査 8, …).
- The checker's core is **required (◎)** for every city: `0270203` (return or hold an application for missing
  documents, recording the 不備書類種別), `0270396` (print the 返戻・保留 notice), `0270217` (error-check review data;
  no approval while a defect remains), `0270199` (auto-judge the 15-day rule from the 事由発生日 and 書類提出日).
  Optional (○): `0270205`–`0270208` (hold lists, reminder letters, a count of reminders sent).
- **The real v2.0 reform added a new document type:** `0270410` (◎) registers the 「監護相当・生計費の負担についての確認書」 required
  for the 3rd-child rule. That is the teammate's "new document format" axis, written by the government.
- The teammate's axis matches Aftershock's design rule ("pick a product whose natural axis is add the next one"),
  and TCC's per-item pricing shows that "add another check" is literally the unit vendors charge for.

## 3. How the three pieces stack (one story, not three)
| Layer | Piece | 90 s share |
|---|---|---|
| Product (the "What", RFS AI for City Hall) | **Intake checker** for 児童手当 新規認定 + 現況届: synthetic application → required documents per household → 返戻・保留 with the missing type → notice | ~25 s |
| Factory (the "How") | Paperclip lanes build it from the official 機能IDs; **Tekigō** proves each ID and re-proves on v2.0 (new 確認書 document, 3rd-child rule) | ~50 s, the headline |
| Sensor (optional) | **Aftershock** prices "add the next benefit" (児童扶養手当) on two agent PRs | ≤ 10 s or cut |

Recommendation: keep Aftershock to one line or the closing slide. Three mechanisms in 90 s blurs the pitch;
past winners had one wedge.

## 4. Lane changes this implies (not applied yet)
- **TK-6 slice:** switch from the 額改定 slice to 1.1 認定請求受付 + 1.2 認定審査 + 5.2/5.3 現況届 + the law-linked IDs.
- **TK-2 oracle:** add `required_documents(household, as_of)`, e.g. the 確認書 only after 2024-10-01 and only when
  an older sibling aged 18–22 counts toward the 3rd child. Mutants: a missing document accepted, 確認書 demanded
  before the reform.
- **TK-7 rehearsal:** 児童扶養手当 becomes the "add another benefit" probe, which doubles as Aftershock's probe if we keep that beat.
- **Data rule:** synthetic applications only (structured JSON, optional rendered images). No real PII, and OCR is out of scope.

## 5. Case against
- The "checker" will read like TCC to a Japanese judge. The difference must stay on screen: **TCC configures rules
  per item by hand (25万円 each); Tekigō builds them from the national spec and proves each one.**
- Document-image reading is where the competitors are strong; we stay on structured submissions.
