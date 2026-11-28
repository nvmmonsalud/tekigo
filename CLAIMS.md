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
| 児童手当 v2.0 has 406 IDs; v1.1 has 386 | 406 / 386 | `tools/extract_spec.py` on `data/raw/*` | Pre, measured |
| v1.1 → v2.0 diff | +65 / −45 (37 renumbered) / 53 text / 12 class / 277 unchanged | `tools/diff_spec.py` | Pre, measured |
| Official revision log for v2.0 | 65 新規付番 / 40 削除 | 改定履歴シート in v2.0 xlsx | Pre, primary |
| Unlogged removals | 6 IDs removed v1.1→v2.0 with no 削除 entry and absent from the redline; 0270311 logged 削除 but present | board script 2026-11-28 | **Pre, UNCONFIRMED**: check against 別紙2 PDFs (TK-3) before saying it on stage |
| Oct 2024 amounts | under 3: 15,000; 3 to high-school age: 10,000; 3rd child on: 30,000 (per month) | cfa mottoouen page | Pre, primary |
| Fujitsu 3 person-months → 4 h | 1 of ~300 change items, own packages | Fujitsu PR 2026-02-17 | Pre, vendor claim |
| _Re-certification time / IDs re-proved / mutants killed_ | _blank_ | Day verdicts | **Day**, never estimate |
