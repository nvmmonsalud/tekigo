# Tekigō (適合): prove every 機能ID

Japan made its 1,788 local governments move 34,366 core systems onto one national specification. That spec gives
every required function a 7-digit **機能ID**. The law puts the city on the hook to prove that every required ID is
implemented, **and that nothing outside the list is**. The national conformance tool checks data formats only;
its own manual says functional conformance is out of scope.

Tekigō is a software factory built on those IDs. Agents build a module function by function from the official spec,
each piece cites its 機能ID, and a deterministic prover checks every ID. When the government publishes a new
revision, Tekigō diffs it and re-builds **only the IDs that changed**, then re-proves (evidence is reused only when
the code behind it is byte-identical; on Dec 5 the revise lanes changed it, so every ID was re-checked). It also catches the case a text
diff misses: an ID whose wording stayed the same while the law behind it changed.

Team entry for c0mpiled-15 (Tokyo, Dec 5, 2026). YC RFS: **AI for City Hall**. Factory stages: spec → codegen →
QA → review → maintenance.

## Workflow dashboard inputs

Run `python3 tools/workflow_import.py serve` and open the [local import workspace](http://127.0.0.1:8791/). Standard imports use the fixed child allowance workflow and checklist. The separate [experimental document workspace](http://127.0.0.1:8791/documents) supports importing sources against reviewed Excel and PDF documents. Select a local source directory for each coverage report. The signed-in Codex CLI designs functional scenarios on import, and a local runner checks their expected business outcomes against the selected product. Saved imports live in `~/Tekigo/imports/` by default. The child allowance materials in this checkout serve as a bundled example. See the [Japanese–English import guide](docs/workflow-dashboard.md).

[`design-system/`](design-system/README.md) holds dashboard components based on the Digital Agency Design System (DADS) v2.18.3. The dashboard does not use them yet.

## The data is real and in this repo

`data/raw/` holds the official 児童手当 (child allowance) 機能要件 workbooks from こども家庭庁, v1.0 → v1.1 → v2.0 →
2026-02 errata, plus the official redline (SHA256 in `data/raw/SHA256SUMS`, URLs in `data/SOURCES.md`).
`tools/extract_spec.py` and `tools/diff_spec.py` turn them into `data/spec/*.json` with no model and no network.

| | v1.1 (2023-03-31) | v2.0 (2024-10-31) |
|---|---|---|
| 機能IDs | 383 live (386 rows; 3 struck through in v1.1) | 406 |
| v1.1 → v2.0 | | +65 added · −42 removed (37 renumbered; −45 as extracted incl. 3 dead v1.1 rows) · 53 text changed · 12 class changed · 277 unchanged |

```bash
python3 tools/diff_spec.py data/spec/v1.1.json data/spec/v2.0.json --out /tmp/d.json   # prints the summary above
```

It also holds デジタル庁's 共通機能 workbooks for **029 申請管理**, the front door every online application passes
through (機能要件 第2.8版, 項目定義書 第1.3版). `tools/extract_common.py` reads them with the stdlib only into
`data/spec/shinsei_kanri.json`. The intake checker's input envelope uses those official item names and statuses
(`docs/contracts/SHINSEI-ENVELOPE.md`, with synthetic samples in `data/fixtures/applications/`).

## Built before Dec 5 / built on Dec 5

The event page doesn't say whether code written before the event is allowed. We assumed it is, and we list exactly
what existed. Tag `pre-event` marks the last commit before Dec 5.

- **Before (Nov 28 → Dec 4):** the harness (`run.sh`, offline test suite, socket guard); the spec extraction and
  diff tools and the official data in `data/`; the frozen contracts (`app/contracts.py`); the law parameters and
  reference oracle with planted mutants (`params/`, `oracle/`); the prover (`app/prover.py`); the result card
  (`app/web/`); the factory driver that turns a spec slice into agent work items (`app/factory.py`); a dress
  rehearsal on a *different* business, 児童扶養手当 (`docs/REHEARSAL.md`); the reviews (`docs/reviews/`); and the pitch
  pack with recorded fallback media (`docs/DEMO-SCRIPT.md`, `docs/JUDGE-QA.md`, `pitch/`).
- **On the day:** the 児童手当 intake checker (`jidou-kit/`), built by Paperclip agent lanes from the official
  機能IDs; its verdicts; and the v1.1 → v2.0 revision run (affected IDs fixed and re-proved).
  _[filled from the day's artifacts]_

## Review trail

The engineering lanes were reviewed after merge and the reviews are committed verbatim in
[`docs/reviews/`](docs/reviews/): contracts, prover + oracle, card + factory, prover hardening. Each review says
whether it was cross-family or same-family (the oracle's TK-8 review was same-family; its contested rules were then
adjudicated cross-family in TK-2b, NVM-318). The evidence for each pitch claim is in [`CLAIMS.md`](CLAIMS.md).

## What this does not claim
- It isn't a certification. It's evidence a city or vendor can hand to the people who certify.
- The mechanism (prove each requirement ID with tests) isn't new; speccheck, KomAInu and SoloTrace do it
  generically. Tekigō's work is the Japanese regime: ◎/○/× per municipality type, the whitelist rule,
  per-ID 適合基準日, and the link between each ID and the law's parameters.
- Many IDs are capability statements (登録・修正・削除・照会ができること). Mapped to a route or screen they are
  *located*. Mapped to code, they are `PROVEN` on their cited tests alone: no law parameter means no oracle and no
  mutants, and the card shows 0/0 on those rows. Only law-linked IDs carry an oracle and mutants.

Potential customers and first pilot: [English / 日本語](docs/PITCH-AND-PILOT.md).

More: [`docs/ONE-PAGER.md`](docs/ONE-PAGER.md) · [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
[`docs/TIMELINE.md`](docs/TIMELINE.md) · [`docs/DEMO-SCRIPT.md`](docs/DEMO-SCRIPT.md) ·
[`docs/JUDGE-QA.md`](docs/JUDGE-QA.md) · [`pitch/DAY-PLAN.md`](pitch/DAY-PLAN.md) · [`docs/reviews/`](docs/reviews/) · [`CLAIMS.md`](CLAIMS.md) · [`specs/LANES.md`](specs/LANES.md) · [`docs/PAPERCLIP.md`](docs/PAPERCLIP.md)
