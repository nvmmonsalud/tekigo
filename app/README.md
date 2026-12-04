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
| `Verdict` | prover output, `fixtures/*.json` for the card | Required `schema_version: 1`; `municipality_type ∈ prefecture designated_city core_city general`; `method ∈ recorded mock live`; ISO 8601 `generated_at`; unique item IDs; `state ∈ STATES` (8); `stale_reason` is non-empty iff `STALE`, otherwise `null`; `state` must be allowed for the item's `class` (matrix below); `PROVEN`, `LOCATED` and `OPTIONAL_DECLARED` need ≥1 citation, ≥1 test and `mutants_killed == mutants_total`; `mutants_killed ≤ mutants_total`. **`summary` must equal `summarize(items)` in value and JSON type**: `{total: int, by_state: {all 8 states: int}, conformant: bool}`. |
| `Slice` | `data/spec/slice.json` (`tools/make_slice.py` only) | `role ∈ build forbidden audit`; `counts` and `count` match the items. Auxiliary: the selftest warns, never fails. |
| `SpecDiff` | `data/spec/diff_*.json` (`tools/diff_spec.py`) | sha256 fields, and the six bucket lengths equal `summary`. Auxiliary: the selftest warns, never fails. |

**States.** `PROVEN, LOCATED, OPTIONAL_DECLARED, OPTIONAL_ABSENT` are conformant. `MISSING, FORBIDDEN_PRESENT,
STALE, UNVERIFIED` are not. `summary.conformant` is true only when every item is conformant and there is at
least one item: an empty verdict is not a pass. An infrastructure failure is `UNVERIFIED` and never a pass.
`./run.sh prove` uses these states; `./run.sh serve` (TK-5) shows them on the result card.

**State/class matrix** (TK-1b, NVM-313; `STATE_CLASSES` in `app/contracts.py`, from `docs/ARCHITECTURE.md` §Verdict
states). `class` is the item's class for the Verdict's `municipality_type`. `raw:`/`mixed:` are the extractor's
unresolved classes. Any other pair fails validation with `… is not allowed for class …`.

| State | ◎ `required` | ○ `optional` | × `forbidden` | ー `na` | `raw:`/`mixed:` | Evidence |
|---|---|---|---|---|---|---|
| `PROVEN` | ✓ | – | – | – | – | ≥1 citation, ≥1 test, every mutant killed |
| `LOCATED` | ✓ | – | – | – | – | ≥1 citation, ≥1 test, every mutant killed |
| `OPTIONAL_DECLARED` | – | ✓ | – | – | – | ≥1 citation, ≥1 test, every mutant killed |
| `OPTIONAL_ABSENT` | – | ✓ | – | – | – | no tests, mutants or oracle cases |
| `MISSING` | ✓ | ✓ ¹ | – | – | ✓ ² | – |
| `FORBIDDEN_PRESENT` | – | – | ✓ ³ | ✓ ⁴ | – | – |
| `STALE` | ✓ | ✓ | ✓ | ✓ | ✓ | `stale_reason` |
| `UNVERIFIED` | ✓ | ✓ | ✓ | ✓ | ✓ | – |

¹ An adopted ○ ID (mapped `code`/`route`/`screen`) whose evidence failed. Declaring it adopted makes it owed.
² The prover fails an unresolved class closed as `MISSING` pending spec adjudication, and never guesses it.
³ Includes the whitelist rule's synthetic rows (`evidence.synthetic_id: true`) and mapped IDs absent from the spec.
⁴ A mapped ー ID is outside this municipality's whitelist, so it is treated like ×.
A conformant state never appears on ×, ー or an unresolved class. `STALE` and `UNVERIFIED` are never a pass, so
they may carry any class (for example, a re-classified or removed ID).

## Fixtures

`app/tests/data/<type>.valid.json` and `<type>.invalid.json`, one pair per type. Each invalid fixture must fail
for the reason given in `INVALID_EXPECT`. If it fails for any other reason, the selftest counts that as a
failure. The fixture IDs are in the unused `02709xx` range and the law values are placeholders, not legal
sources. Copy their shape, never their numbers.

## Prover (TK-4)

```sh
./run.sh prove --spec v2.0 --sut examples/toy-sut --out /tmp/verdict.json
./run.sh prove --spec v2.0 --sut examples/toy-sut --since v1.1 --previous /tmp/old.json
./run.sh prove --spec v2.0 --sut examples/toy-sut --previous /tmp/old.json --mark-stale
```

Exit codes: **0** conformant, **1** valid nonconformant Verdict, **2** invalid input / CLI error.
Output defaults to stdout; `--out` publishes by atomic rename. All Spec, LawParams, Mapping and Verdict inputs
and outputs, including private worker responses, use the frozen validators. No dependency was added.
No subcommand is a stub any more: `prove` (TK-4), `serve` (TK-5) and `factory` (TK-6) are all real.

Python SUT ABI:

- `mapping.json` entries use `relative/file.py:function` references. Tests use
  `relative/test_file.py:TestCase.test_method` and must be real `unittest.TestCase` methods.
  Python path components must be identifiers. `kind: route|screen` adds `entrypoint` with the concrete Python
  function reference; `ref` stays the route or screen name. No shell commands are accepted as tests.
- Each cited function and test needs its own `# 機能ID: 0270xxx` immediately before its definition/decorators,
  or inside the function (including its docstring). A free-standing comment cannot supply function evidence.
  Every cited test must execute the mapped function. Skips, expected failures, assertion failures and test errors
  fail evidence (`MISSING`); runner crashes, timeouts and unreadable Python are `UNVERIFIED`.
- Law links come from the `ids` on LawParams entries, not a second handwritten map. A law-linked mapping adds
  `oracle_method`: `monthly_amount`, `explain`, `payment_months`, `required_documents` or `check_application`.
  The concrete function has the same arguments and result shape as that oracle method. Use a module-level
  adapter for instance methods, asynchronous functions or other application interfaces.
- The prover compares per-run seeded generated households (default 24, configurable with `--households`) plus
  TK-2's hand-derived boundary inputs. Eight fixed boundary dates are supplemented with at least 24 random
  dates from October 2022 through December 2026. One random seed is used throughout a proof and recorded as
  `evidence.probe_seed`; `--seed N` replays it for diagnosis (a public fixed seed is not fresh evidence). It tests complete, empty and individually
  incomplete document sets. Oracle `OutOfDomain` cases are counted as excluded; SUT exceptions inside the
  verified domain count as mismatches. This is sampled evidence, not a proof for all possible inputs.
- For each matching TK-2 mutant, the prover first checks whether its selected method differs from the reference
  on an in-domain probe. Otherwise it records `not_applicable` and does not include it in killed/total counts.
  Applicable behavior replaces the SUT's cited function in a fresh subprocess **before tests import it**.
  A kill needs an executed replacement and an assertion failure, with no errors, skips or expected failures.
  A law-linked ID needs at least one applicable mutant and every applicable mutant killed to reach `PROVEN`.
  Route/screen capability IDs reach `LOCATED` after an executed smoke test; code mappings need an observed
  unittest assertion in every cited test and reach `PROVEN` (zero mutants for non-law code); adopted optional IDs reach `OPTIONAL_DECLARED`
  only after the same checks appropriate to their law links. Optional absence is `OPTIONAL_ABSENT`.

Whitelist inventory recognizes Python route decorators (`.route`, `.get`, `.post`, `.put`, `.patch`, `.delete`,
`.websocket`), `add_route`, keyword `add_url_rule`/`register_handler`, `ROUTES`/`HANDLERS` dictionaries, and
functions named `handle_*`, `handler_*`, `*_handler`, `do_*`. Unresolved supported registrations fail closed.
An unmapped handler emits a `FORBIDDEN_PRESENT` row with a deterministic unused seven-digit synthetic ID
(starting at `9999999`), `evidence.synthetic_id: true` and the actual `whitelist_ref`. A mapped forbidden/NA or
unknown ID also fails, without duplicating its handler violation. Absent forbidden/NA IDs have no row.
Unresolved extractor classes (`raw:`/`mixed:`) fail as `MISSING` pending spec adjudication; the original
class is preserved and never guessed.
This inventory is static: arbitrary metaprogramming, non-Python endpoints and framework-specific dynamic
registration need an explicit inventory extension before use. It is not a general application discovery tool.

Each execution uses the selected interpreter, a fresh empty HOME, a minimal environment, a timeout and
process-group cleanup. The trusted supervisor (`_prover_worker.py`) never imports the SUT: it owns the oracle,
probe expectations, recursive JSON comparisons, mutant applicability and the final report. A separate executor
(`_sut_runner.py`) supplies untrusted RPC observations. Its stdout is a different pipe, and `close_fds=True`
prevents inheritance of the supervisor's report descriptor. A forged worker Verdict written to fd 1 followed
by `os._exit(0)` is an invalid RPC response and produces `UNVERIFIED` with an infrastructure reason.

Both processes use `-I -S -B`: no PYTHONPATH, user site, `.pth` startup code, or script directory precedes the
stdlib. The executor has only the stdlib and a fresh SUT snapshot on its import path. It has no loaded oracle
modules; an import finder also denies `oracle` and `app`. Attempting such an import is an infrastructure/policy
failure (`UNVERIFIED`, `OracleImportDenied`), rather than evidence of an incorrect law answer. Ordinary wrong
answers, including wrong nested JSON types, produce `MISSING`. Every cited test must call the target; code
mappings also need an observed unittest assertion. Mutants preserve `__name__`, `__qualname__`, `__module__`,
annotations and docstrings via `functools.wraps`, so the reviewed metadata tripwire no longer kills mutants.

`implementation_hash` covers each file's relative name and exact bytes, including README files. The prover
skips paths with any component named `__pycache__`, `.DS_Store`, `.pytest_cache`, `.mypy_cache`,
`.ruff_cache` or `.git` when it hashes the SUT, scans Python files and copies the worker snapshot.
Bytecode writing is disabled. A fresh trusted bytecode prefix also avoids repository engine caches. The parent hashes
SUT inputs and engine files again after execution; a changed engine makes every row `UNVERIFIED`, while a
changed SUT invalidates execution evidence. Edits inside a worker snapshot also fail as infrastructure.

The explicit socket guard blocks Python socket connections, DNS and datagram sends, and supports `ssl`.
**This is process separation and accidental-network prevention, not an OS sandbox for hostile code.** Native
code, external binaries, deliberate import-finder removal, inspection of another process, explicit reads of
host files or replacement of the executor's tracing/unittest internals remain outside its security boundary.
Test counts and call/assertion traces are observations from the untrusted executor; assertion presence does
not prove that it checks the returned value. `PROVEN` still assumes a cooperative SUT and a trusted host and
oracle. For hostile vendors, use OS isolation of filesystem, process access and network. The private report
pipe prevents the specific stdout forgery; it is not a general hostile-code attestation system.

Incremental evidence stores `basis` (text, all municipality classes, linked law values/source entries in force at
the spec release), `evidence_spec_version`, `inputs_hash` and `evidence_hash`. Each item also has an HMAC-SHA256
`attestation` over its state, class and evidence. Reuse requires that signature, the same SUT files/mapping,
engine, law inputs, household count and municipality. Unauthenticated or edited previous rows are re-executed;
`--mark-stale` makes unchanged unauthenticated rows `UNVERIFIED` instead of retaining a passing state.
`UNVERIFIED` and `STALE` are always retried. Authenticated unchanged rows retain their evidence byte-for-byte
and carry item-level `carried_forward: true` and `carried_from_spec_version`, so they cannot be mistaken for
fresh execution. Their original seed remains in the evidence. `--since` creates a baseline in the same process
if no `--previous` is supplied. A new seed applies to newly executed evidence, not authenticated carried rows.

By default, the signing key is random and held only in the parent process; a saved Verdict from another CLI
invocation is safely re-proved. For persistent reuse, supply `--reuse-key-file /operator/private/key` (at least
32 random bytes, outside the SUT directory). Keep that operator key secret and inaccessible to the SUT using
OS permissions/isolation; it is never passed to a subprocess or written into evidence. Rotating it forces a
re-proof. HMAC detects edits without the key, but cannot prevent replay of authentic unchanged evidence,
compromise of the operator/host/key, or a dishonest test runner inside the SUT. `evidence_hash` alone is a public
content fingerprint, not authentication. The test-only golden key is public and must never be an operator key.

`--mark-stale --previous` checks the saved verdict's municipality without running tests. With only `--since`,
the CLI proves that baseline first. Changed text/class/law or removed genuine IDs become `STALE`; new
required/unresolved IDs get `MISSING`, new optional IDs `OPTIONAL_ABSENT`, and absent forbidden/NA IDs no row,
matching the state/class matrix. Authenticated synthetic whitelist violations remain `FORBIDDEN_PRESENT`.
All required and optional target IDs are represented, so adding an unimplemented required ID cannot leave
`conformant: true`. The toy is intentionally far smaller than the full spec.

Official spec dates are taken from `data/SOURCES.md`; custom Specs need an extra `as_of: YYYY-MM-DD`.
Fresh probe seeds make default evidence vary between runs. With an explicit seed and operator key,
`generated_at` defaults to `SOURCE_DATE_EPOCH` (Unix epoch when unset), so repeated identical inputs emit identical
JSON. Set `--generated-at` to an RFC 3339 timestamp such as `2026-12-05T10:00:00+09:00` for a wall-clock label.
The CLI validates it before loading the proof inputs. `method` is `live`:
these tests execute now; a reproducible timestamp is not a claim of historical execution.

## Evidence fingerprint and the toy golden (board, 2026-11-30)

`engine_hash` covers only what the prover executes: `app/__init__.py`, `app/contracts.py`, `app/prover.py`,
`app/_prover_worker.py`, `app/_sut_runner.py`, `app/guard/sitecustomize.py` and `oracle/*.py` (not tests). Changing any of these
invalidates every verdict's evidence (by design) and the pinned `app/tests/golden/toy-verdict.json`. Unrelated
modules (`app/web/`, `app/factory.py`) do not. After an engine change, regenerate the golden ONLY if the
non-hash fields are unchanged; a changed state or count is a behaviour change and needs review first:

```bash
python3 -c "import json; from pathlib import Path; from app import prover as P; from app.tests import test_prover as T; \
  v = P.prove(T.REAL_SPEC, T.PARAMS, Path('examples/toy-sut'), seed=20241001, reuse_key=b'tekigo golden test key, not a secret'); \
  Path('app/tests/golden/toy-verdict.json').write_text(json.dumps(v, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')"
git diff --stat app/tests/golden/   # then inspect: only *_hash fields may differ
```

F16 remains a documented trust limit: `engine_hash` covers repository engine bytes, not the interpreter binary
or stdlib. `-I -S` disables site hooks for subprocesses, but the selected interpreter and its stdlib remain
operator-trusted dependencies. Cross-interpreter golden checks exercise 3.9 and a newer Python; matching
repository fingerprints are not proof of identical runtimes. Hashes before/after cannot detect a change that
is restored between those checks, and already imported parent modules require a fresh prover process after
an engine upgrade.

The TK-4b golden intentionally changes states/counts under its explicit lane authorization. Its reviewed
state/count table is recorded in `docs/reviews/NVM-316-tk4b-hardening.md`; all unrelated fixture fields and
source spec/parameter data retain their existing meanings.
