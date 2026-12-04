# Tekigō: architecture

## The loop

```text
 official spec (xlsx, v1.1)            law parameters (児童手当法, effective-dated)
        │ tools/extract_spec.py                │ params/jidouteate_law.json
        ▼                                      ▼
 data/spec/v1.1.json ──► FACTORY DRIVER ─► Paperclip issues, one per 中項目 slice
                              │              (each lists its 機能IDs, class for the target municipality type,
                              │               the law params it touches, and the citation rule)
                              ▼
                  builder lanes (Paperclip NVM Labs agents) write jidou-kit/
                  every function and test carries  `# 機能ID: 0270201`
                              │
                              ▼
 PROVER (deterministic, no model on the verdict path)
   1. citations   : code + tests citing each ID (grep, AST)
   2. behaviour   : run tests; for law-linked IDs also run the reference oracle on generated households
   3. sabotage    : mutate the cited code (age cap ±1 year, 3rd-child count, sibling-22 rule, income cap) → tests must fail
   4. whitelist   : every route/handler must map to a ◎/○ ID; × IDs and unmapped features are violations
   5. class rules : ◎/○/× evaluated for the chosen municipality type (一般市区町村 by default)
                              │
                              ▼
 verdict.json (per 機能ID) ──► result card (one row per ID, EN gloss, method chip recorded | mock | live)
                              │
 new revision v2.0 ──► tools/diff_spec.py + params diff ──► affected-ID set ──► re-issue only those slices
                                                          ──► re-prove only those IDs; all others carry forward
```

## Verdict states (contract, frozen in TK-1)

| State | Meaning | Counts as conformant? |
|---|---|---|
| `PROVEN` | Cited code + passing test that calls the cited function and asserts. Law-linked IDs also need ≥ 1 oracle case with 0 mismatches and ≥ 1 applicable sabotage mutant, every one killed. An ID with no law parameter has no oracle and no mutants (0/0), so its `PROVEN` is test evidence only (`app/prover.py:408-427`) | yes |
| `LOCATED` | Capability ID mapped to a concrete route or screen and a smoke test hits it; no behavioural claim | yes, labelled |
| `OPTIONAL_DECLARED` / `OPTIONAL_ABSENT` | ○ ID: implemented, or declared not adopted | yes |
| `MISSING` | ◎ for this municipality type, with no citation or a failing test | **no** |
| `FORBIDDEN_PRESENT` | A × ID is implemented, or a route maps to no ID (whitelist rule, 基本方針 §5.1.4) | **no** |
| `STALE` | The ID's text, class or law params changed since its evidence was produced. Must re-prove | **no** until re-proved |
| `UNVERIFIED` | Infrastructure failure (test runner crashed, timeout) | **no**, never a pass |

`STALE` is what a text diff can't produce on its own. `0270201`'s requirement text is identical in v1.1 and v2.0,
but its law params (`amount_by_age_and_order`, `eligible_child_age_cap`, `third_child_sibling_rule`) changed on
2024-10-01, so its old evidence goes stale.

## Contracts (TK-1 freezes these in `app/contracts.py` with `--selftest`, `schema_version: 1`)

- `Spec` = `data/spec/<ver>.json` as written by `extract_spec.py` (already committed).
- `LawParams` = `params/jidouteate_law.json`: `{param: [{effective_from, value, source_url, quote}]}`.
- `Mapping` = `mapping.json` in the system under test: `{機能ID: {kind: code|route|screen, ref, tests: [...]}}`.
  Vendors are already required to provide this per ID (基本方針 §5.1.4); we make it machine-readable.
- `Verdict` = `{schema_version, spec_version, municipality_type, method, generated_at, items: [{id, state, class,
  evidence: {citations, tests, mutants_killed, mutants_total, oracle_cases}, gloss_en, stale_reason}], summary}`.

Frozen in TK-1: `app/contracts.py` is authoritative and `app/README.md` has the per-field rules. Two decisions
made while freezing: `Mapping.kind` also takes `not_adopted` (a ○ ID declared not adopted → `OPTIONAL_ABSENT`),
and `summary = summarize(items)` = `{total, by_state, conformant}`.

## The factory is Paperclip (the "How")

| Factory stage | Who does it | Evidence a judge can open |
|---|---|---|
| Spec | Official xlsx → JSON (tool, no model) | `data/spec/*.json`, SHA256 |
| Plan | Factory driver splits by 中項目 into issues, each carrying its IDs | Paperclip issue bodies |
| Build | NVM Labs builder lanes (Full-stack Engineer, Integration Engineer) | lane branches, ID citations |
| Verify | Tekigō prover (deterministic) + QA lane (different model family) | `verdict.json`, mutant log |
| Review | Head of Engineering reviews the merged slice; board merges the exact reviewed sha | review comment + merge sha |
| Maintain | v2.0 revision → affected IDs → re-issued lanes | diff JSON, second verdict |

Models stay off the verdict path. The only model output on the card is the English gloss, labelled as such.

## Reused from Aftershock (`../3-aftershock/app/`)

Contract-as-code with selftest; fixtures-only UI; DOM-escaped rendering; `cache: no-store`; the
`recorded | mock | live` method chip; atomic publish of `verdict-latest.json`; the offline replay agent; the
no-network test guard (`sitecustomize` socket subclass). Copy the pattern, not the code paths.
