# `app/`: contracts (TK-1, frozen at `schema_version = 1`)

`app/contracts.py` is the single source of truth for every JSON shape that crosses a lane boundary. It is stdlib
only. Each validator returns its input on success and raises `ContractError` naming the failing location. It
never uses `assert`, so `python -O` can't switch validation off.

```bash
./run.sh selftest                               # contract selftest + app/ unit tests
python3 -m app.contracts --selftest             # selftest only
python3 -m app.contracts Verdict path/to.json   # validate one file (Spec|LawParams|Mapping|Verdict|Slice|SpecDiff)
./run.sh diff v1.1 v2.0                         # tools/diff_spec.py on two committed specs, prints the summary
```

## Rules for every lane

1. **Import the validators. Don't copy them.** `from app.contracts import validate_verdict, summarize, STATES, …`.
   Validate what you write before you write it, and what you read when you read it.
2. **Only the Head of Engineering changes this file**, plus `app/tests/data/*`. If a
   contract is wrong for your lane, comment on your issue with the file, the field and the case. Don't
   work around it locally. Any change that is not backward compatible bumps `SCHEMA_VERSION`, and every
   validator rejects a mismatch.
3. **Allowed extra keys:** LawParams entries, Mapping entries, Verdict items and `evidence` may carry extra keys
   (for example `note`, `ids`, `evidence_hash`, `evidence_spec_version`). The required keys and their types are
   fixed. Readers must ignore keys they don't know.
4. **No model output on the verdict path.** `gloss_en` is the only model-written field, and it is labelled on the card.

## The shapes

| Type | File | Key rules |
|---|---|---|
| `Spec` | `data/spec/v*.json` (written by `tools/extract_spec.py` only) | 7-digit IDs, unique, prefixed by `business_id`; `class` per municipality type ∈ `required optional forbidden na` or the extractor's `raw:…`/`mixed:…` escapes (never guess those); `count == len(requirements)`; `text` may be `""` (blank rows in the official v1.0/v1.1 workbooks). No `schema_version`: versioned by `version`. |
| `LawParams` | `params/jidouteate_law.json` | `{param: [{effective_from, value, source_url, quote}]}`, snake_case names, entries strictly ascending by `effective_from`. `value` is any JSON: number, string, **list** (e.g. `required_documents`), object, or `null` (abolished). `source_url` is http(s) or `"UNVERIFIED"`; `quote` is non-empty (verbatim or `"UNVERIFIED"`). Optional top-level `schema_version` (must be 1). `law_param_at(doc, name, as_of)` returns the entry in force. |
| `Mapping` | `mapping.json` in the system under test | `{機能ID: {kind, ref, tests: [str]}}`, `kind ∈ code route screen not_adopted`. `not_adopted` declares that a ○ ID is not adopted: `ref` is the reason and `tests` is `[]`. Optional `schema_version` (must be 1). |
| `Verdict` | prover output, `fixtures/*.json` for the card | Required `schema_version: 1`; `municipality_type ∈ prefecture designated_city core_city general`; `method ∈ recorded mock live`; ISO 8601 `generated_at`; unique item IDs; `state ∈ STATES` (8); `stale_reason` is non-empty iff `STALE`, otherwise `null`; `PROVEN` needs ≥1 citation, ≥1 test and `mutants_killed == mutants_total`; `mutants_killed ≤ mutants_total`. **`summary` must equal `summarize(items)`**: `{total, by_state: {all 8 states}, conformant}`. |
| `Slice` | `data/spec/slice.json` (`tools/make_slice.py` only) | `role ∈ build forbidden audit`; `counts` and `count` match the items. Auxiliary: the selftest warns, never fails. |
| `SpecDiff` | `data/spec/diff_*.json` (`tools/diff_spec.py`) | sha256 fields, and the six bucket lengths equal `summary`. Auxiliary: the selftest warns, never fails. |

**States.** `PROVEN, LOCATED, OPTIONAL_DECLARED, OPTIONAL_ABSENT` are conformant. `MISSING, FORBIDDEN_PRESENT,
STALE, UNVERIFIED` are not. `summary.conformant` is true only when every item is conformant and there is at
least one item: an empty verdict is not a pass. An infrastructure failure is `UNVERIFIED` and never a pass.
The same goes for `./run.sh prove` and `serve` while they are stubs: both exit 3.

## Fixtures

`app/tests/data/<type>.valid.json` and `<type>.invalid.json`, one pair per type. Each invalid fixture must fail
for the reason given in `INVALID_EXPECT`. If it fails for any other reason, the selftest counts that as a
failure. The fixture IDs are in the unused `02709xx` range and the law values are placeholders, not legal
sources. Copy their shape, never their numbers.
