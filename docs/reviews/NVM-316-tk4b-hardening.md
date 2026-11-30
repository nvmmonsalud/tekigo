# TK-4b prover hardening

Scope: TK-8 findings F1–F7 and F9–F13, plus F16 documentation. The repository contracts,
reference oracle, original parameter/spec inputs, and `data/raw/` are unchanged.
No dependencies were added. The absent repository `AGENTS.md` was checked for; the
supplied Integration Engineer instructions and `specs/LANES.md` TK-4 govern this lane.

## Test-first evidence

Before changing the engine, the repository-root empty-HOME suite passed **169 tests**
on Python 3.9.6 (one optional openpyxl test skipped). The first adversarial suite had
**15 tests, 14 failures** in 13.980 seconds on the unchanged engine. Every requested
finding had a failing regression. The supplemental unchecked-pyc test already passed
on this Apple Python (which redirects its bytecode cache); the data-file bypass still
failed for F3. The newer-Python gate also exercises the poisoned cache.

| Finding | Regression(s) in `app/tests/test_prover_hardening.py` | Behavior after fix |
|---|---|---|
| F1 | `test_f1_forged_report_and_exit_is_infrastructure` | Valid worker Verdict forged to fd 1 plus `os._exit(0)` is `UNVERIFIED`, infrastructure; executor has no report descriptor |
| F2 | `test_f2_identity_tripwire_does_not_kill_mutants`, `test_f2_oracle_import_is_denied` | Metadata-only assertions kill no mutants; oracle import is `UNVERIFIED` with `OracleImportDenied` |
| F3 | `test_f3_data_file_edit_cannot_reuse_pass`, `test_f3_unchecked_pyc_is_not_executed` | Binary/data edits invalidate reuse; fresh cache-free snapshots execute source with bytecode writing off |
| F4 | `test_f4_new_target_ids_have_rows_and_cannot_pass` | Required/unresolved additions `MISSING`, optional additions `OPTIONAL_ABSENT`; no false conformant summary |
| F5 | `test_f5_checkout_under_tests_hashes_oracle` | Oracle files included even under an absolute checkout path containing `tests` |
| F6 | `test_f6_engine_change_during_run_is_unverified`, `test_f6_app_cannot_shadow_stdlib` | Before/after engine check fails closed; isolated startup puts stdlib first |
| F7 | `test_f7_edited_previous_cannot_upgrade_and_carry_is_labelled` | Recomputed public fingerprints cannot authenticate an edited row; unchanged authenticated rows labelled carried |
| F9 | `test_f9_probe_month_overfit_is_rejected_and_seed_recorded` | Correct-only-in-public-months SUT rejected; per-run seed recorded |
| F10 | `test_f10_code_without_assertion_not_located_and_matrix_valid` | Code without observed assertion is `MISSING`; adopted optional failures and mapped NA rows follow TK-1b matrix |
| F11 | `test_f11_nested_float_months_do_not_match_integer_months` | Float months fail recursive comparison against integer months |
| F12 | `test_f12_every_cited_test_must_call_target` | Calling test cannot cover for a second `pass` test |
| F13 | `test_f13_synthetic_violation_is_not_removed_requirement` | Synthetic whitelist row stays `FORBIDDEN_PRESENT` against identical spec |

Additional checks cover persistent-key reuse and key rotation, fresh/replayed seeds,
nested bool/int and tuple/list distinctions, real v1.1→v2.0 required-ID coverage,
loaded supervisor repository modules being contained in the engine manifest, and
per-test call counts preserving standard unittest class-fixture behavior.

## Boundary and carry-forward decisions

The supervisor owns reference evaluation, comparison, applicability and the final
report. The executor inherits separate RPC stdio and no report descriptor. It has no
oracle modules, ROOT/PYTHONPATH or site hooks; an import finder denies `oracle`/`app`.
The import-policy violation is infrastructure (`UNVERIFIED`), not evidence of a wrong
law answer. Mutants retain the original function metadata with `functools.wraps`.

Each item is HMAC-authenticated in the parent process. Without an operator key file,
reuse is process-local and a subsequent CLI invocation re-proves saved evidence.
Persistent reuse needs a private key of at least 32 bytes outside the SUT directory.
The executor never receives it. Key rotation re-proves. Carried items retain original
evidence/seed and explicitly say `carried_forward` and `carried_from_spec_version`.
`--mark-stale` also fails untrusted unchanged rows as `UNVERIFIED`.

These changes prevent the reported stdout forgery, ordinary oracle imports, metadata
tripwire and edited-cache bypasses. They do not turn Python into an OS sandbox.
SUT-owned tests still supply trace/assertion observations, so assertion presence does
not establish a dependency on the returned value. Deliberate runner tampering, native
code, host filesystem/process access, key compromise, replay of authentic evidence,
and changes restored between hash checks require stronger operator isolation or are
outside this attestation's claim. Interpreter/stdlib bytes are not hashed (F16);
`-S` excludes site `.pth` hooks. See `app/README.md` and `CLAIMS.md`.

## Toy and golden delta

The toy implements its own age, amount, income and intake rules. `law.json` is a
byte-for-byte copy of the existing cited parameter data, and `cases.json` freezes
hand-derived TK-2 tables as JSON; neither code nor tests import the oracle. The
existing model's `in_care` convention is retained pending F8's separate legal review.
The planted forbidden `0270063` and missing required `0270396` remain.

The golden uses seed **20241001** and the explicitly public **test-only** signing key
in `ToyGoldenTests`. Production runs use fresh random seeds and a private operator
key when saved evidence must be reusable. On fresh seeds, additional applicable
mutants can expose gaps in the toy tests; this is sampled evidence.

| ID / field | Old golden | New golden | Reason |
|---|---:|---:|---|
| All item states and summary state counts | 354 rows; PROVEN 4, OPTIONAL_DECLARED 3, OPTIONAL_ABSENT 152, MISSING 194, FORBIDDEN_PRESENT 1; other states 0; conformant false | unchanged | Independent toy agrees with reference and kills the applicable mutants under the pinned replay seed |
| `0270201` oracle_cases | 225 | 801 | Per-run seeded households and 24 additional random dates |
| `0270203` oracle_cases | 484 | 2086 | Additional dates and complete/empty/each-missing document inputs |
| `0270203` oracle_excluded | 144 | 480 | Generated pre-domain document checks excluded explicitly |
| `0270217` oracle_cases | 484 | 2086 | Same intake probe expansion |
| `0270217` oracle_excluded | 144 | 480 | Same pre-domain exclusions |
| `0270410` oracle_cases | 137 | 545 | Additional random document probes |
| `0270410` oracle_excluded | 72 | 240 | Additional pre-domain exclusions |

No other pre-existing state/count fields change. Mutant killed/total counts remain
9/9, 6/6, 2/2 and 5/5 respectively. Added evidence fields are the replay seed,
engine hash and per-test call/assertion observations; item attestations authenticate
the result. All existing non-hash, non-count values (basis, citations, tests, gloss,
class, reasons, timestamps and summary) are unchanged. Evidence fingerprints update
for the engine and standalone implementation. The golden's public test key is never
a production key.
