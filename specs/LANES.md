# Tekigō lanes (Paperclip, NVM Labs, project "Tekigō (適合)")

Each `## TK-n` section below is posted verbatim as that issue's description. Shared rules for every lane:

- **Repo:** `/Users/nvmmonsalud/Projects/hackathon/c0mpiled-15/6-tekigo` (`main`). You work in your own
  `git_worktree`. Read `README.md`, `docs/ARCHITECTURE.md` and `CLAIMS.md` first.
- **Python 3.9+, stdlib only**, except `openpyxl` inside `tools/`. No new dependencies without saying why in your
  done comment. `openpyxl` is installed in the USER site (`~/Library/Python/3.9/...`), so it disappears under an
  empty `HOME`; any test that needs it must `skipUnless` it is importable. Read `data/spec/*.json`, not the xlsx.
- **Offline:** tests must pass with no network and an empty `HOME` (`HOME=$(mktemp -d) python3 -m unittest`).
  Never call a model API from code or tests.
- **Never edit `data/raw/`.** `data/spec/*.json` is regenerated only by `tools/extract_spec.py`
  (`data/spec/slice.json` only by `tools/make_slice.py`).
- **Cite, don't invent:** every legal number needs a `source_url` and a verbatim `quote` you read. If you can't
  read the source, write `UNVERIFIED` and say so.
- **Disposition (required):** done = issue status `done` + ONE comment with branch name, full head sha (or
  `uncommitted` + exact file list if your sandbox can't write `.git`; do NOT block on that, the board commits for
  you), the test command, and its pass count. Blocked = status `blocked` + what you need. Questions = a comment.

## TK-1 Contracts as code + selftest + run.sh skeleton
Freeze the contracts in `docs/ARCHITECTURE.md` §Contracts as `app/contracts.py` (`schema_version = 1`):
`Spec` (validator for `data/spec/*.json`), `LawParams`, `Mapping`, and `Verdict` with the seven states
(`PROVEN, LOCATED, OPTIONAL_DECLARED, OPTIONAL_ABSENT, MISSING, FORBIDDEN_PRESENT, STALE, UNVERIFIED`).
Provide `python3 -m app.contracts --selftest` that validates every committed `data/spec/*.json`, plus one valid and
one invalid fixture per type, and rejects a schema_version mismatch.
Add `run.sh` with the subcommands `selftest | diff A B | prove (stub) | serve (stub)`.
Acceptance: the selftest passes; `app/tests/` (unittest) ≥ 10 tests; no network. Write `app/README.md` stating the
contract rules for the other lanes. This lane unblocks TK-4, TK-5 and TK-6, so keep it small and ship first.

## TK-2 Law parameters + reference oracle + sabotage mutants
Write `params/jidouteate_law.json` (shape in ARCHITECTURE §Contracts): effective-dated values for
`amount_by_age_and_order`, `eligible_child_age_cap`, `third_child_sibling_rule` (who counts toward 第3子,
incl. the 22-year rule), `income_limit` (exists before 2024-10-01, abolished after), and `payment_months`.
Each entry needs `source_url` + verbatim `quote` from こども家庭庁 or e-Gov 児童手当法. The post-reform amounts are
on https://www.cfa.go.jp/policies/kokoseido/jidouteate/mottoouen . Find a primary source for the PRE-reform values;
mark `UNVERIFIED` if you can't.
Then `oracle/jidouteate.py`: pure function `monthly_amount(household, as_of)`, plus a household generator (fixed
seed) and ≥ 40 table cases straddling 2024-10-01 (ages 2/3, 15/18, the 3rd child with an older sibling aged 19–22,
income above or below the old cap). Then `oracle/mutants.py`: ≥ 8 named sabotage mutants (age cap off by one year,
siblings 19–22 not counted, 3rd-child 15,000 instead of 30,000, income limit still applied after the reform, …).
The oracle's own tests must kill all of them. Map each param to the 機能IDs it feeds (see `data/spec/slice.json`
`law_params`).
**Intake checker (the Dec 5 product, `docs/TEAMMATE-IDEA.md`):** add a `required_documents` param (effective-dated list
of documents per household situation, each with `source_url` + verbatim `quote` from こども家庭庁's 認定請求 guidance,
or `UNVERIFIED`) and a pure `required_documents(household, as_of)` in `oracle/jidouteate.py`. Anchor case: the
「監護相当・生計費の負担についての確認書」 (`0270410`) is required only on/after 2024-10-01 and only when a sibling aged
18–22 counts toward the 3rd child. Add `check_application(application, as_of)` → `{status: accept | hold, missing:
[document types]}` (the 返戻・保留 of `0270203`; no approval while anything is missing, `0270217`). Inputs are
synthetic structured JSON only: no real PII, no images, no OCR. Add ≥ 12 table cases and ≥ 3 more mutants (a missing
document accepted; 確認書 demanded before 2024-10-01; 確認書 not demanded for a counted 19–22 sibling).
Acceptance: `python3 -m unittest discover -s oracle/tests` passes; mutant kill table (all ≥ 11) in the done comment.

## TK-3 Audit: the 6 "unlogged removals" against the official PDFs
Board diff (`data/spec/diff_v1.1_v2.0.json` vs the 改定履歴シート in `data/raw/jidouteate_kinou_v2.0.xlsx`)
says these IDs exist in v1.1 but are absent from v2.0, with no 削除 entry and no strike-through in the redline:
`0270023 0270074 0270212 0270227 0270321 0270371`. It also says `0270311` is logged 削除 but still present.
Check against the official 別紙2_機能要件 PDFs (v1.1: `.../7f38ee74/20230523_jichitaijoho_system_jidouteate_03.pdf`,
v2.0: `.../801f49fd/20241105_jichitaijoho_system_jidouteate_21.pdf`, and the 2026-02 正誤表
`.../e5e40030/20260205_jichitaijoho_system_jidouteate_35.pdf`; base URL in `data/SOURCES.md`). Download them
into a temp dir outside the repo and extract text with what's installed (`pdftotext` if present, else Python).
For each ID: present in v1.1 PDF? present in v2.0 PDF? mentioned in the 正誤表? Is it explained elsewhere (e.g.
merged into another ID)? Write `docs/AUDIT-unlogged-removals.md` with a table, page numbers and quotes, and a
one-line verdict: CONFIRMED / EXPLAINED / WRONG. Do not editorialize. Update the `CLAIMS.md` row only with that verdict.

## TK-4 Prover engine
`app/prover.py`: given a Spec, LawParams, a system-under-test dir with `mapping.json`, and a municipality type,
emit `Verdict` JSON. Steps: (1) citations, i.e. find `機能ID: 0270xxx` in code and tests (regex + Python AST);
(2) run the cited tests (subprocess, timeout, a no-network guard as in Aftershock's `sitecustomize`); (3) for
law-linked IDs, compare the SUT against `oracle/` on generated households; (4) mutation, i.e. apply TK-2's mutants
to the SUT's cited functions where they apply, and require the SUT's tests to fail; (5) whitelist, i.e. any route or
handler without a mapped ◎/○ ID → `FORBIDDEN_PRESENT`; a mapped × ID → `FORBIDDEN_PRESENT`; (6) `STALE` when an
ID's text, class or law params differ between the evidence's spec version and the target version.
`./run.sh prove --spec v2.0 --sut examples/toy-sut --since v1.1` re-proves only affected IDs and carries the rest
forward with their old evidence hash. Ship `examples/toy-sut/` (hand-written, ~8 IDs, one planted × violation,
one missing ◎) so the prover can be shown failing. Acceptance: unittest ≥ 20 tests; toy-sut verdict pinned in a
golden file; deterministic across runs.

## TK-5 Result card
`app/web/` static page reading only `fixtures/*.json` Verdicts. One row per ID: ID, state chip, class for the
municipality type, English gloss (from the Verdict), evidence counts (tests, mutants killed/total, oracle cases),
and a stale reason. Filters by state; a summary bar; a method chip (`recorded | mock | live`). Port Aftershock's
card rules (`../3-aftershock/app/`): DOM-escaped text, `cache: no-store`, clear the whole card on load error, picker
buttons only for fixtures that load. Include an injection fixture (`<img onerror>`, `<script>`) that must render as
text. `./run.sh serve` on :8766. Restraint design: one blue accent, Inter + mono for IDs, hairlines, weight ≤ 600.

## TK-6 Factory driver (spec slice → Paperclip work items) + replay builder
The slice is the **intake checker** (`docs/TEAMMATE-IDEA.md`): `data/spec/slice.json` v2, generated by
`tools/make_slice.py` (never hand-edit; `--check` is pinned in `tools/test_tools.py`). Plan only `role: build` items
(1.1 認定請求受付, 1.2 認定審査, 5.2 現況届受付, 5.3 現況審査, plus the law-linked and 2.5 第三子加算 IDs); `role:
forbidden` items go into every work item's "must NOT implement" list; `role: audit` items are never planned.
`app/factory.py plan --spec v1.1 --slice data/spec/slice.json --municipality general` → `factory/plan.json`, one
work item per 中項目 with its IDs, class, law params and the citation rule; plus the Paperclip issue payloads
(`title`, `description`) it would create. DO NOT call the Paperclip API; the board posts them. `app/factory.py
replay --from factory/recorded/` applies recorded builder outputs into a fresh SUT dir (the offline path for
rehearsals). `app/factory.py revise --from v1.1 --to v2.0` → the affected-ID work items only. Acceptance: unittest;
plan for the slice is deterministic and pinned.

## TK-7 Dress rehearsal on a different business (児童扶養手当)
Download the 児童扶養手当 機能要件 xlsx (こども家庭庁, same site family) into `data/raw/rehearsal/` with a SHA256 and
`data/SOURCES.md` row, extract it, pick an 8–12 ID slice **from its intake sections** (認定請求受付 / 認定審査 /
現況届, the same shape as the 児童手当 slice), run the full loop (plan → build in the replay or a real lane → prove →
card), and time each step (`date +%s`). Write `docs/REHEARSAL.md`: wall time, failures, fixes needed.
It also prepares the **"add another benefit" probe**. The 児童手当 checker is only built on Dec 5, so measure what
can be measured now: in a `## Add-another-benefit` section, list which parts of the rehearsal build are
benefit-generic intake code (document list, 返戻・保留 + notice, 15-day rule, no-approval-while-missing) and which are
benefit-specific. That list is the Dec 5 probe spec (and Aftershock's, if that beat survives).
This is the run the "built before Dec 5" section points to. Starts after TK-4, TK-5 and TK-6.

## TK-8 Review: prover + oracle
Read-only review of the TK-4 and TK-2 branches as merged on `main`. Write `REVIEW.md` at the worktree root with a
severity table (CRITICAL/HIGH/MEDIUM/LOW) + Top 3 with line citations. Focus: can any state be reached by a
gamed SUT (tests that assert nothing, mutants that never apply, citations in comments only)? Give a reproduction
boolean per finding before any judgement. Don't modify other files.

## TK-9 Pitch pack + fallback video
Update `docs/DEMO-SCRIPT.md` and `docs/JUDGE-QA.md` from the rehearsal's real numbers; every number must cite
`CLAIMS.md`. Record a fallback screen capture of the card (Playwright, no screenshots in the recorded context) to
`pitch/fallback/`. Write `pitch/DAY-PLAN.md`: a minute-by-minute plan for a team of 2, with a cutoff + fallback per step.

## TK-10 (stretch, parked) GBrain evidence brain + MCP query
Export each Verdict item as a GBrain page (`gbrain` CLI if installed; else markdown in gbrain's page format) so a
city's agent can ask "which test proves 0270201?" over MCP. Only after TK-7.
