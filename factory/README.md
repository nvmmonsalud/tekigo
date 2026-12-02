# `factory/`: the factory driver's outputs (TK-6)

`app/factory.py` turns the spec slice into work items, one per 中項目, each with the Paperclip issue payload
(`title`, `description`) it would create. **It never calls the Paperclip API or a model.** The board posts the payloads.

```bash
python3 -m app.factory plan --spec v1.1 --slice data/spec/slice.json --municipality general   # -> factory/plan.json
python3 -m app.factory revise --from v1.1 --to v2.0                                          # -> factory/revise_v1.1_v2.0.json
python3 -m app.factory replay --from factory/recorded/ --out /tmp/sut --plan factory/plan.json
python3 -m app.factory plan --check && python3 -m app.factory revise --check                  # exit 1 if a pinned file is stale
./run.sh factory plan ...                                                                     # same, via run.sh
```

| File | What | Pinned by |
|---|---|---|
| `plan.json` | v1.1, 一般市区町村: 6 work items, 41 IDs (23 ◎ / 18 ○), must-NOT `0270063` | `app/tests/test_factory.py` |
| `revise_v1.1_v2.0.json` | the affected IDs only: 31 (13 implement, 10 re-prove, 8 retire), 23 carried forward | same |
| `recorded/` | six recorded mock builder layers for `replay`, one per v1.1 work item (41 IDs; see `recorded/README.md`) | — |

## What goes into a work item

- **IDs:** the slice's `role: build` IDs that are ◎/○ for the municipality type **in that spec version**. ー IDs,
  IDs missing from the version and `raw:`/`mixed:` classes are listed under `excluded` with the reason.
  `role: audit` IDs are never planned, and neither are the 3 dead v1.1 rows (`0270023`, `0270074`, `0270321`, CLAIMS.md).
- **Must NOT implement:** every `role: forbidden` ID (and any build ID that is × for the municipality type), in every item.
- **Law params:** from the slice's `law_params` (which `tools/make_slice.py` reads from `params/jidouteate_law.json`),
  with every effective-dated entry, its `source_url`, the `oracle/jidouteate.py` functions that depend on it and the
  `oracle/mutants.py` mutants that attack the ID.
- **Citation rule:** `# 機能ID: 0270xxx` in code and tests plus a `mapping.json` entry (`app.contracts.validate_mapping`).
- `sha256` of the item (excluding `issue`), so a recording can say which version of the item it answers.

`plan.json` is not a frozen `app.contracts` type: only this module reads it. `factory.validate_plan` checks its
invariants: no ID twice, no dead row, no planned ID on the must-NOT list, and every description names every
`機能ID: <id>` it plans and every must-NOT ID.

## `revise`: which IDs are affected

From `data/spec/diff_<from>_<to>.json` (sha256 checked against both specs) plus the law params in force on the two
spec dates (改定履歴シート, `data/SOURCES.md`: v1.1 2023-03-31, v2.0 2024-10-31):

| Action | When |
|---|---|
| `implement` | new in the target version (with `renumbered_from` if the diff says so), or its class moved into ◎/○ |
| `re-prove` | text changed, class changed for the municipality type (○→◎ says a `not_adopted` no longer conforms), or **a law param it reads changed** (`0270201`: same text, new amounts and age cap) |
| `retire` | removed (with `renumbered_to`) or moved out of ◎/○: stop citing it, drop its mapping entry |

Everything else in either plan is `carried_forward` and keeps its evidence.

## Recording format (`replay`)

```text
factory/recorded/
  027-1.1/                    one directory per work item; the name must equal record.key
    record.json               {"kind": "tekigo.factory.record", "record_version": 1, "key": "027-1.1",
                               "builder": "<lane / model>", "plan_item_sha256": "<work item sha256, optional>",
                               "mapping": {機能ID: {kind, ref, tests}}, "retire": [機能ID, ...] (optional)}
    files/...                 the files the builder wrote, relative to the SUT root
```

`replay` copies every layer into a **fresh** directory (default: a new temp dir), merges the mappings into
`mapping.json` (validated), and writes `replay.json` (method `recorded`, layers, per-record file sha256s, warnings).
In one layer, two records may not map the same ID or write the same path with different bytes. A later `--from`
layer overrides earlier files and mapping entries, and its `retire` list drops mapping entries (the v2.0 overlay).
Symlinks and recorded `mapping.json` / `replay.json` are refused, and so is an `--out` that is a symlink or
contains `..`. Existing ancestors of `--out` are resolved once (so `/tmp` is fine); every write stays inside that
resolved directory and never follows a link. With `--plan`, replay warns about what the prover
will flag: must-NOT IDs mapped, IDs outside their work item, planned IDs nobody mapped, retired IDs still mapped.
Replay never filters a recording. The prover makes the call.
