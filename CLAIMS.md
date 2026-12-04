# Claims ledger

Every number in the pitch must have a row here. **Pre** = known before the event; **Day** = measured on Dec 5.

| Claim (as worded) | Value | Source | Status |
|---|---|---|---|
| Systems in scope / missed the FY2025 deadline | 34,366 / 10,013 (29.1%) | デジタル庁 20260630_policies_local_governments_doc_1.pdf | Pre, primary |
| Municipalities with ≥1 late system | 1,015 of 1,788 (56.8%) | same | Pre, primary |
| Main cause of delay | vendor SE shortage (事由4: 9,590 systems) | same | Pre, primary |
| Cumulative spec revisions / pages of standards | 115 / 10,491 | 日本時事新聞 2026-11-13, citing デジタル庁 deck of 2026-11-11 | Pre, **secondary**: fetch the deck before stage |
| Running cost change | ≈1,400億円 → ≈2,500億円 (1.8×) | same, plus 総務省 001063741.pdf | Pre, primary (総務省) |
| National tool excludes functional conformance | "機能標準化基準への適合性の確認は本試験の対象外" | 適合確認試験実施手順書 第4.1版 §はじめに 2 | Pre, primary |
| City bears primary responsibility; whitelist rule | 基本方針 §5.1.4 | soumu 000984489.pdf | Pre, primary |
| 児童手当 v2.0 has 406 IDs; v1.1 has **383 live** | 406 / 383 (386 rows extracted; 3 are dead v1.1 rows: `0270023`, `0270074` struck through, `0270321` struck-through blank) | `tools/extract_spec.py` on `data/raw/*` + strike-through check 2026-11-30 + TK-3 audit | Pre, measured. Pitch says **383 → 406** |
| v1.1 → v2.0 diff | +65 / **−42 live** (−45 as extracted, incl. the 3 dead v1.1 rows; 37 renumbered + 5 real deletions, 3 of them unlogged) / 53 text / 12 class / 277 unchanged | `tools/diff_spec.py` + the row above | Pre, measured. Pitch says **+65 / −42**. Extractor fix (skip struck rows) is a follow-up; tests pin the raw extraction |
| Official revision log for v2.0 | 65 新規付番 / 40 削除 | 改定履歴シート in v2.0 xlsx | Pre, primary |
| Unlogged removals | **3** active v1.1 requirements (`0270212` 所得制限の判定, `0270227`, `0270371`) are absent from the v2.0 body with no 削除 entry or stated successor; `0270311` is logged 削除 (v2.0 history p. 14) yet still in the body (p. 69) | `docs/AUDIT-unlogged-removals.md` (TK-3, official PDFs, page-cited) | Pre, primary. The original "6 IDs" claim (board script 2026-11-28) was **WRONG**: `0270023`/`0270074` were already struck through and logged in v1.1, `0270321` was a blank row. Say "3", never "6" |
| Government plain-language page vs statute | こども家庭庁's archived page defines the age cap as 「18歳の誕生日後の最初の3月31日」; 児童手当法第3条 says 「十八歳に達する日以後」 (= the day before the birthday, 年齢計算ニ関スル法律). They disagree for children born on 1 April; Tekigō's oracle follows the statute | `params/jidouteate_law.json` (`third_child_sibling_rule` note, `age_reckoning`), oracle cases A17/A24 | Pre, primary (TK-2) |
| Prover caught a real legal bug | The cross-family adjudication (TK-2b, NVM-318) CONFIRMED that a supported 兄姉等 aged 19–22 counts without being "in care" (児童手当法第6条第2項第2号, 施行規則第1条の3の2第2項): one case goes **20,000 → 40,000 yen**. Re-proving the independent toy SUT against the corrected oracle flagged it: **4 PROVEN → MISSING, 5 oracle mismatches** (2 + 1 + 1 + 1 across `0270201`, `0270203`, `0270217`, `0270410`; sum of `oracle_mismatches` in the cited verdict. An earlier draft said 37; no committed artifact carries 37); after mirroring the corrected rule: 4 PROVEN, 0 mismatches, every new mutant killed | `docs/evidence/f8-toy-caught-verdict.json`, `docs/reviews/NVM-305-tk8-prover-oracle.md` (F8), NVM-318, `examples/toy-sut/README.md` | Pre, measured. Caveat: our agents wrote both the toy and the oracle; this demonstrates the mechanism, it is not a third-party catch |
| Second-benefit dress rehearsal | 児童扶養手当 v4.0 (official xlsx, 442 IDs), 10-ID intake slice, download → plan → recorded synthetic build → prove → verified card in **340 s** (epoch 1796014776–1796015116, includes inspection and adapter authoring; plan → card alone **94 s**, 1796014895–1796014989). Pitch says **"download to verified card in 340 seconds"**, never "plan to card in 340"; verdict NOT conformant (0 PROVEN: no 児童扶養手当 oracle exists yet), byte-identical on repeat; 8 portability gaps (NVM-319) | `docs/REHEARSAL.md`, `docs/rehearsal/evidence/timing.tsv` | Pre, measured (TK-7) |
| Oct 2024 amounts | under 3: 15,000; 3 to high-school age: 10,000; 3rd child on: 30,000 (per month) | cfa mottoouen page | Pre, primary |
| Fujitsu 3 person-months → 4 h | 1 of ~300 change items, own packages | Fujitsu PR 2026-02-17 | Pre, vendor claim |
| _Re-certification time / IDs re-proved / mutants killed / PROVEN total N and law-linked K (rows with oracle cases > 0 and mutants > 0)_ | _blank_ | Day verdicts | **Day**, never estimate |

Prover trust boundary (TK-4b): `PROVEN` is sampled evidence against the committed reference model, under a
cooperative SUT/trusted-host assumption. The supervisor's report pipe and oracle run outside the SUT process;
untrusted tests still supply their own call/assertion observations. This is not certification or an OS sandbox.
The toy now implements its own rules with cited parameter data; its hand-derived test tables remain public,
and fresh seeded probes can expose gaps in those tests. Existing legal-model concerns (TK-8 F8/F14/F15) are
outside this prover lane. Interpreter and stdlib bytes are not included in `engine_hash` (F16).
