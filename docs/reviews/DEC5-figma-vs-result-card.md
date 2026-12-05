# Figma redesign vs the result card: audit (Dec 5)

Compares the Figma file **Tekigo** (page `Tekigo`, 3 screens + `Tekigō components`) with the shipped result card
`app/web/index.html` and its contracts (`app/contracts.py`, `docs/ARCHITECTURE.md` §Verdict states).

The question this answers: is the Figma file a picture of the card we have, or a proposal for a different one?
**It is a proposal.** Its numbers are right. Its state model, its views and one of its example findings differ from
the code. Six decisions are listed at the end. None of them should be settled in CSS.

## 1. Where the numbers come from: they check out

Every count in Figma reconciles with `docs/evidence/dec5-jidou-kit-v2.0-stale-verdict.json` (the v1.1 build judged
against v2.0, 399 IDs, method `live`) and `app/web/fixtures/pipeline.json`.

| Figma | Code / evidence | Match |
|---|---|---|
| 399 IDs, 「v1.1 で構築した製品を第2.0版で判定」 | stale verdict `summary.total` 399 | ✓ |
| 引用のある機能ID 36 / 399, テストのある機能ID 36 / 399 | 36 cited, 36 tested | ✓ |
| 法令の正解表 7,228 cases; 壊したコードの検出 31 / 31 | oracle 7,228; mutants 31/31 | ✓ |
| 禁止機能 0 | `FORBIDDEN_PRESENT` 0 | ✓ |
| 806 cases per law-linked row (0270201, 0270238, 0270304) | `oracle_cases` 806 each | ✓ |
| Spec: v1.1 386 rows, 3 struck, 383 live; v2.0 406; +65 / −42; 53 text, 12 class, 277 unchanged | `pipeline.spec` | ✓ |
| Plan: 6 work items, 41 IDs (◎ 23 / ○ 18), counts 20·7·1·7·5·1, must-not 0270063 | `pipeline.plan` | ✓ |
| Revise: 31 affected, 13 implement / 10 re-prove / 8 retire | `pipeline.revise` | ✓ |

The code-level / system-level split (34 + 365) is new. It also reconciles with the verdict's `by_state`:

| Code state (count) | Figma code level | Figma system level |
|---|---|---|
| `PROVEN` 10 + `OPTIONAL_DECLARED` 11 = 21 | 一致 0 + ルール型だが正解表がない 3 | 実装あり・未確認 18 |
| `STALE` 104 (65 changed + 39 removed) | 再検証待ち 9 | 規格変更・要再確認 56 + 規格から削除 39 |
| `MISSING` 149 | 未実装 15 | 未実装 134 |
| `OPTIONAL_ABSENT` 125 | 任意・未採用 7 | 任意・未採用 118 |
| total 399 | 34 | 365 |

The 39 規格から削除 match the 39 `STALE` items whose `stale_reason` is `removed from target spec`.

**Caveats:**
- The card ships no 399-ID fixture. `verdict-latest.json` does not exist yet, and the closest committed one,
  `verdict-recorded-toy-stale.json`, has 400 IDs with a different breakdown.
- The post-revise verdict (`dec5-jidou-kit-v2.0-verdict.json`: 353 IDs, 27 PROVEN, 0 STALE) is the Day's headline
  result. The Figma file shows only the pre-revise picture.

## 2. State model: 13 chips vs 8 states (the main gap)

`判定チップ` has 13 variants. The contract has 8 states, pinned by `app/tests/test_web.py`.

| Figma chip | Code state | Note |
|---|---|---|
| 一致 | `PROVEN` (with oracle) | |
| 一部確認 | `PROVEN` (no oracle) | **New split.** Figma demotes PROVEN-without-oracle. See decision D2 |
| 基準値なし | `PROVEN` (no oracle)? | Unclear how it differs from 一部確認. Both read as "rule-type, no answer table" |
| 未確認 | `PROVEN` / `OPTIONAL_DECLARED` at system level | "code and self-tests exist, nobody has operated it" |
| 受入確認済 | — | **No code equivalent.** Needs user attestation data (the item `attestation` field is a prover hash, not a user sign-off) |
| 不一致 | — | An oracle mismatch is `MISSING` today ("failing test"). Figma wants it shown separately |
| 任意・採用 | `OPTIONAL_DECLARED` | At system level these 11 are merged into 実装あり・未確認 instead |
| 任意・未採用 | `OPTIONAL_ABSENT` | |
| 未実装 | `MISSING` | |
| 禁止機能あり | `FORBIDDEN_PRESENT` | |
| 再検証待ち | `STALE` (law params) | |
| 規格変更・要再確認 | `STALE` (text / class) | |
| 規格から削除 | `STALE` (`removed from target spec`) | |
| **—** | **`LOCATED`** | **Missing from Figma** |
| **—** | **`UNVERIFIED`** | **Missing from Figma.** This is the "infrastructure failure, never a pass" state. A card that cannot show it can read as a pass |

The `方式チップ` variants 実行 / 記録 / モック map 1:1 to `live` / `recorded` / `mock`. ✓

## 3. Headline metric changed

- **Code:** "Conformant / Not conformant", with `X / N IDs conformant for this municipality type`. Conformant means
  PROVEN, LOCATED and both OPTIONAL states (`CONFORMANT_STATES`). For this verdict that is 146 / 399.
- **Figma:** there is no conformance headline. It shows two separate ratios instead: 「0 / 34 件が基準値と一致」 and
  「0 / 365 件を受入確認済」.

This is a product decision, not a styling one: the card's one-line answer changes from "is it conformant?" to
"how much is verified?"

## 4. Views and structure

| Figma | Code |
|---|---|
| 3 tabs: コードレベル / システムレベル / 仕組み | 2 views: Verdict / How it works |
| ① Two-level summary, then a code-level diff table: 判定, 要件原文, なぜ合っていないか, 規格 vs 製品, 修正箇所 | One table: ID, state, class, EN gloss, cites, tests, mutants, oracle, stale reason |
| ② System level: work-item progress, requirement → 確認項目 decomposition (動作 / 管理項目 / 注記), 確認済 / 不可 / 未確認 per item, evidence upload, 「製品で開く」 | Does not exist |
| ③ 仕組み: 5-step strip | How it works: the same 5 steps, same sources ✓ |
| No fixture picker, scope toggle (demo slice / all), EN gloss, per-row mutant/oracle counts, sha256 | All present |
| All Japanese | English UI, Japanese column header 機能ID, `lang="en"` |

Screen ② implies a write path: users record results and attach evidence. The card is read-only by design, with no
network beyond `fixtures/*.json`. That makes it a new subsystem, not a view.

## 5. Data the design needs that the schema does not have

1. **Counterexamples**, for example 「第3子・1歳 → 規格 30,000円／製品 15,000円」. Figma's own footnote says schema v1
   only stores mismatch counts. This needs `contracts.py` v2: first failing input, the expected value and the
   actual value.
2. **Code-level / system-level classification per ID.** Figma marks it as a keyword-based estimate, not yet
   reviewed.
3. **Requirement text, plus the source file and row** (「原文：…xlsx 機能要件シート 335行目」). This is available in
   `data/spec/*.json` but not in the Verdict.
4. **User attestation records** (確認項目 results and evidence) for 受入確認済.
5. **A run date.** Figma shows 「2026-12-05 実行」. The evidence verdicts pin `generated_at` to the epoch, and the
   README rule is to show "generated: pinned for reproducibility". The date has to come from somewhere explicit,
   such as `recorded_from` or a commit timestamp, and not be invented.

## 6. Factual errors in the Figma examples

- **0270273 「削除ができない…製品には削除がなく、取消（論理削除）だけがある」 is wrong for this product.**
  `jidou-kit/jidou_kit/status.py:144-146` has `# 機能ID: 0270273` and a hard `delete()`. The cited test is
  literally `test_register_update_inquire_delete`. The screen is labelled 「表示例」, but it presents this as a
  finding. Replace it with a true example before anyone demos it.
- **0270199 is shown as 「ルール型の要件なのに…正解表がない」.** The verdict has it as `PROVEN` with 0 oracle cases,
  which the contract allows: an ID with no law parameter has no oracle (`app/prover.py:408-427`). Figma is really
  arguing that the 15-day rule *should* be a law parameter. That claim is fair, but it belongs in `params/`, not in
  a chip.
- **0270284 on ③ is shown as → 任意・未採用.** That matches `pipeline.revise.showcase.expect_state`
  (`OPTIONAL_ABSENT`). The Day build actually produced `OPTIONAL_DECLARED` (commit `61baaaa`). The card's How it
  works view has the same issue, so this is not Figma drift; both show the planned state, not the result.

## 7. Components

| Figma component | In code |
|---|---|
| 判定チップ (13) | `.st.<STATE>` spans (8) |
| 方式チップ (3) | `#method` `.chip` ✓ |
| タブ (3) | `.views` buttons (2) |
| Button (Default / Pressed / Disabled) | `.filters button` (`aria-pressed`, `:disabled`) ✓ |
| Jump button (Enabled true / false) | `.jump` (`:disabled`) ✓ |
| 確認項目 (確認済 / 不可 / 未確認) | — |

## Decisions needed

- **D1. Is the Figma file the target?** If yes, this is a v2 card plus a schema v2, not a restyle. If no, mark the
  file as exploration so nobody builds from it.
- **D2. Does PROVEN without an oracle stay PROVEN?** Figma says no (一部確認). The contract says yes, labelled as
  test evidence only. Whichever wins, the other has to change.
- **D3. Add `LOCATED` and `UNVERIFIED` to Figma.** This is not optional. `UNVERIFIED` is the fail-closed state.
- **D4. Should STALE be split three ways in the contract** (law params / text-class / removed)? The data already
  allows it (`stale_reason`). It is a display decision unless the conformance rules differ.
- **D5. Headline:** conformance (code) or two verification ratios (Figma)?
- **D6. System-level self-attestation (screen ②):** commit to building it or cut it. It is the only part that needs
  a write path and user data.

**Cheapest next step if D1 is "yes":** first fix the 0270273 example and add the two missing chips in Figma (D3).
Then do schema v2 for counterexamples (§5.1) before touching `index.html`. The table on screen ① cannot be built
without that data.
