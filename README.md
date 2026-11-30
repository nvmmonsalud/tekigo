# Tekigō (適合): prove every 機能ID

Japan made its 1,788 local governments move 34,366 core systems onto one national specification. That spec gives
every required function a 7-digit **機能ID**. The law puts the city on the hook to prove that every required ID is
implemented, **and that nothing outside the list is**. The national conformance tool checks data formats only;
its own manual says functional conformance is out of scope.

Tekigō is a software factory built on those IDs. Agents build a module function by function from the official spec,
each piece cites its 機能ID, and a deterministic prover checks every ID. When the government publishes a new
revision, Tekigō diffs it, re-builds and re-proves **only the IDs that changed**. It also catches the case a text
diff misses: an ID whose wording stayed the same while the law behind it changed.

Team entry for c0mpiled-15 (Tokyo, Dec 5, 2026). YC RFS: **AI for City Hall**. Factory stages: spec → codegen →
QA → review → maintenance.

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

## Built before Dec 5 / built on Dec 5

The event page doesn't say whether code written before the event is allowed. We assumed it is, and we list exactly
what existed. Tag `pre-event` marks the last commit before Dec 5.

- **Before:** the spec extraction and diff tools, the prover, the result card, the factory driver that turns a spec
  slice into agent work items, and a dress rehearsal on a *different* business (児童扶養手当).
- **On the day:** the 児童手当 module, built by the agents from the official spec, then re-certified against v2.0.
  _[filled from the day's artifacts]_

## What this does not claim
- It isn't a certification. It's evidence a city or vendor can hand to the people who certify.
- The mechanism (prove each requirement ID with tests) isn't new; speccheck, KomAInu and SoloTrace do it
  generically. Tekigō's work is the Japanese regime: ◎/○/× per municipality type, the whitelist rule,
  per-ID 適合基準日, and the link between each ID and the law's parameters.
- Many IDs are capability statements (登録・修正・削除・照会ができること). Those are *located*, not *proven*.

More: [`docs/ONE-PAGER.md`](docs/ONE-PAGER.md) · [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
[`docs/TIMELINE.md`](docs/TIMELINE.md) · [`docs/DEMO-SCRIPT.md`](docs/DEMO-SCRIPT.md) ·
[`docs/JUDGE-QA.md`](docs/JUDGE-QA.md) · [`CLAIMS.md`](CLAIMS.md) · [`specs/LANES.md`](specs/LANES.md) · [`docs/PAPERCLIP.md`](docs/PAPERCLIP.md)
