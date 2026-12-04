# Tekigō code fixes · 4 December 2026

FIX-7, FIX-8 and FIX-9 are implemented in the working tree. The final app runs on Python 3.15.2 and 3.9.6 each passed 226 of 228 tests. The two live HTTP tests hit the same socket-bind permission error at baseline. Both oracle runs passed all 41 tests. Both tools runs passed 34 tests and skipped one. The commands and failure lines follow.

## 1. Baseline

Commands below run from the worktree root unless a temporary baseline copy is specified. Set `D=/private/tmp/tekigo-fix.lPKmdTiZ` to read this run’s temporary scripts and full transcripts. The directory was created with `mktemp -d /private/tmp/tekigo-fix.XXXXXXXX`.

| Command | Output |
|---|---|
| `git rev-parse HEAD` | `b75940f7e835b09556356bee87ab434fbca00392` |
| `git status --porcelain=v1 --branch` | `## review/dec4-code-fixes` |
| `python3 --version` / `/usr/bin/python3 --version` | `Python 3.15.2` / `Python 3.9.6` |
| `HOME=$(mktemp -d) ./run.sh selftest` | `PASS  contracts selftest, schema_version 1, 0 failure(s)`. `Ran 213 tests in 46.286s`, `FAILED (errors=2)` |
| `HOME=$(mktemp -d) python3 -m unittest discover -s oracle/tests` | `Ran 32 tests in 1.439s`, `OK` |
| `HOME=$(mktemp -d) python3 -m unittest discover -s tools -p 'test_*.py'` | `Ran 34 tests in 0.426s`, `OK (skipped=1)` |

## 2. FIX-7 · Mark-stale checks the specified system

**Tests written first.** The command was `python3 -m unittest -v` followed by the five `app.tests.test_prover.ProverTests` method IDs below. `stale-red.log` reports `Ran 5 tests in 0.960s` and `FAILED (failures=5)`.

| Test method | Pre-fix failure line |
|---|---|
| `test_mark_stale_detects_changed_implementation_without_running_tests` | `AssertionError: Tuples differ: ('PROVEN', None) != ('STALE', 'implementation changed')` |
| `test_mark_stale_detects_changed_engine` | `AssertionError: Tuples differ: ('PROVEN', None) != ('STALE', 'engine changed')` |
| `test_mark_stale_detects_full_law_inputs_change` | `AssertionError: 'MISSING' != 'STALE'` |
| `test_mark_stale_cli_rejects_missing_sut_without_writing` | `AssertionError: 0 != 2` |
| `test_mark_stale_since_without_previous_never_proves` | `AssertionError: must not execute` |

During integration, two more test-first cases covered municipality selection. The same unittest command with `test_mark_stale_cli_changes_target_municipality` and `test_mark_stale_cli_defaults_to_previous_municipality` produced `AssertionError: 2 != 1` and `AssertionError: 2 != 0`, both followed by `prove: previous evidence must be live and for the same municipality`. The final focused run in `stale-municipality-green.log` reports `Ran 6 tests in 1.602s`, `OK`.

**Change.** `app/prover.py:69` defines the shared input digest. Both `invalidate()` at `app/prover.py:104` and `prove()` at `app/prover.py:406` use the SUT bytes, engine, basis, municipality, household count and, on law-linked rows, the full law inputs. `app/prover.py:75` uses signed component fingerprints to identify the changed inputs. Genuine basis changes keep their existing reasons and priority. Newly generated synthetic whitelist rows also have fingerprints. A legacy synthetic row without an input fingerprint becomes STALE with `evidence inputs unavailable`. Legacy rows with only a combined fingerprint can identify a changed component only as far as their recorded information permits.

The CLI at `app/prover.py:569` requires a previous live verdict for mark-stale. With `--since` alone the earlier CLI executed a baseline proof. With an explicit municipality the CLI now checks the target municipality and updates the output classes. Omitting it preserves the previous municipality. `test_mark_stale_detects_changed_implementation_without_running_tests` guards worker execution, and `app/web/make_fixtures.py:205` passes the toy SUT to the stale-card builder.

**Original CLI rerun.** `sh "$D/stale-exploits.sh"` copied `examples/toy-sut` to a temporary directory, proved it with `--spec v2.0 --seed 20241001 --reuse-key-file "$TASK_DIR/key" --out "$TASK_DIR/previous.json"`, and ran `python3 -m app.prover --spec v2.0 --sut <path> --previous "$TASK_DIR/previous.json" --reuse-key-file "$TASK_DIR/key" --mark-stale --out <output>` twice. The first path did not exist. For the second, the script replaced `return sum(payments)` with `return 0` in the copy's `amount()`.

~~~text
prior PROVEN: 4
prove: SUT must be an existing readable directory
missing SUT exit: 2, output exists: no
broken amount exit: 1
0270201: STALE implementation changed
PROVEN: 0
~~~

## 3. FIX-8 · Intake rejects malformed fields

**Pre-change compatibility.** `PYTHONPATH=. python3 "$D/intake-audit.py"` checked the committed application files against their exact expected `status` and `missing` list, all three case tables against their expected answers, 200 generated households across five dates, and the intake probes for 24 households with seed 20241001. The command printed the following before and after the fix. `cmp "$D/intake-audit.log" "$D/rerun-audit.log"` exited 0.

~~~text
counts: {'fixtures': 20, 'intake_cases': 20, 'amount_cases': 62, 'payment_cases': 3, 'prover_households': 200, 'prover_check_probes': 2582}
strictness or expected issues: 0 []
~~~

The reference year was absent in 16 of 20 intake cases, so an absent year in a present residence map still defaults to `True`. The child defaults remain `supported=False` and `in_care=True`. This measurement also pins the held 確認書 decision.

~~~python
from oracle.cases import INTAKE_CASES
from oracle.jidouteate import ORACLE
from collections import Counter
print('missing year:', [c['id'] for c in INTAKE_CASES if str(ORACLE.income_reference_year(c['as_of'])) not in c['application']['household']['claimant']['jan1_resident_here']])
print('fixture statuses:', dict(Counter(c['expected']['status'] for c in INTAKE_CASES)))
print('I16:', next(c['expected'] for c in INTAKE_CASES if c['id'] == 'I16'))
~~~
`PYTHONPATH=. python3 -` with the above input printed

~~~text
missing year: ['I01', 'I02', 'I03', 'I04', 'I05', 'I06', 'I07', 'I08', 'I09', 'I10', 'I11', 'I16', 'I17', 'I18', 'I19', 'I20']
fixture statuses: {'accept': 10, 'hold': 10}
I16: {'status': 'hold', 'missing': ['kakuninsho']}
~~~

**Tests written first.** `python3 -m unittest discover -s oracle/tests -p 'test_intake_validation.py' -v` produced `Ran 9 tests in 0.006s` and `FAILED (failures=12, errors=4)`. Subtests account for the failure count. The rerun passed all nine.

| Test method | Pre-fix failure or error |
|---|---|
| `test_submitted_dict_does_not_count_false_values_as_documents` | `AssertionError: ValueError not raised` |
| `test_residence_strings_do_not_suppress_income_proof` | `AssertionError: ValueError not raised` for both `"false"` and `"no"` |
| `test_employee_is_required_even_if_missing_documents` | `AssertionError: ValueError not raised` |
| `test_child_flags_must_be_booleans_even_for_noncounted_child` | `AssertionError: ValueError not raised` for both child flags |
| `test_employee_and_residence_types_checked` | `AssertionError: ValueError not raised`, `AttributeError: 'str' object has no attribute 'get'`, `AttributeError: 'NoneType' object has no attribute 'get'` |
| `test_missing_residence_map_is_rejected` / `test_missing_submitted_is_rejected` | `AssertionError: ValueError not raised` |
| `test_submitted_must_be_list_of_strings` | `AssertionError: ValueError not raised` and `TypeError: 'NoneType' object is not iterable` |
| `test_malformed_input_mutants_are_killed` | `ImportError: cannot import name 'MALFORMED_INPUT_MUTANTS' from 'oracle.mutants'` |

`python3 -m unittest tools.test_envelope.Schema.test_intake_boolean_shapes_are_checked -v` produced `AssertionError: [] == []` for six malformed requests, then `FAILED (failures=6)`. Its fixed rerun reports `Ran 1 test in 0.004s`, `OK`.

**Change.** `oracle/jidouteate.py:246` checks claimant and child field types before deciding which documents are needed. `oracle/jidouteate.py:265` requires a list of strings before treating submissions as a set. `oracle/mutants.py:227` adds `submitted_dict_keys` and `truthy_residence_string`. `oracle/tests/test_intake_validation.py:67` checks that each mutant accepts the request for which the reference raises. These are boundary tests, so the valid-household behavioral mutant counts keep their original meaning.

`tools/make_applications.py:95` emits the two optional boolean child properties and the required typed claimant properties. Its stdlib validator at `tools/make_applications.py:190` checks the schema for each year-map value. The envelope requires booleans for every supplied year. The oracle checks the applicable year. `submitted` already had a schema requiring an array of strings. `python3 tools/make_applications.py --check` printed `data/spec/shinsei_envelope.schema.json + 20 applications: up to date`. `git diff --name-only HEAD -- data/raw/ oracle/cases.py data/fixtures/applications/` printed nothing.

**Original intake rerun.** `PYTHONPATH=. python3 "$D/intake-exploits.py"` applied the dictionary to I03, the two strings to year 2024 in I12, and the omitted employee field to I02. Output was

~~~text
submitted dictionary ValueError: application.submitted must be a list of strings
reference-year false string ValueError: household.claimant.jan1_resident_here.2024 must be a bool
reference-year no string ValueError: household.claimant.jan1_resident_here.2024 must be a bool
omitted employee ValueError: household.claimant.employee must be a bool
~~~

## 4. FIX-9 · Verdicts enforce the state matrix and timestamp grammar

**Tests written first.** `HOME=$(mktemp -d) python3 -m unittest -v app.tests.test_contracts.ReviewFix9 app.tests.test_contracts.ReviewNVM312.test_p1_state_class_compatibility_matrix` produced `Ran 7 tests in 0.010s`, `FAILED (failures=13)`. Each of these failing methods reported `AssertionError: ContractError not raised`.

| Test method | Inputs accepted before the fix |
|---|---|
| `test_optional_proven_and_located_are_rejected` / `test_p1_state_class_compatibility_matrix` | Two optional-state pairs in each method |
| `test_optional_absent_cannot_carry_test_or_mutant_evidence` | A test plus 0/5 mutant evidence |
| `test_optional_absent_each_evidence_field_must_be_empty` | Each of tests, mutant total, mutant kills and oracle cases |
| `test_generated_at_rejects_non_rfc3339_forms` | Compact offset, newline separator, seven fractional digits, missing zone |

The positive `test_generated_at_accepts_fractional_z_and_colon_offset` and `test_optional_absent_allows_citations` already passed on 3.15.2. A separate retrospective check of `git show HEAD:app/contracts.py` in the temporary baseline copy ran `/usr/bin/python3 -m unittest -v app.tests.test_contracts.ReviewFix9.test_generated_at_accepts_fractional_z_and_colon_offset` and reproduced `app.contracts.ContractError: verdict.generated_at: not ISO 8601: '2026-11-30T00:00:00.5Z'`.

**Change.** `app/contracts.py:50` restricts PROVEN and LOCATED to required IDs. `app/contracts.py:336` rejects tests, mutants and oracle cases on OPTIONAL_ABSENT. The matrix at `app/README.md:49` reflects those rules. Citations remain allowed. `app/contracts.py:31` defines one ASCII timestamp grammar. `app/contracts.py:291` full-matches it, pads the optional fractional seconds for 3.9 and normalizes `Z` for calendar parsing.

**Committed verdict inventory.** `PYTHONPATH=. python3 "$D/contracts-inventory.py"` inspected the root shape of every tracked JSON file returned by `git ls-files '*.json'`, including both rehearsal verdicts. Before the fixes and after regeneration it reported

~~~text
verdict documents: 17 valid: 16 invalid: 1
invalid documents: [('app/tests/data/verdict.invalid.json', 'verdict.items[0270901].evidence: PROVEN needs every mutant killed')]
OPTIONAL_ABSENT rows: 1020 with citations: 0
~~~

**Original contract rerun.** `PYTHONPATH=. python3 "$D/contracts-exploits.py"` produced the following. Running the same command with `python3.14` and `/usr/bin/python3` gave the same outcomes. Comparing the output with the version line removed gave exit 0 on both comparisons.

~~~text
3.15.2
optional PROVEN: verdict.items[0270901].class: PROVEN is not allowed for class 'optional'; allowed: ['required'] (app/README.md state/class matrix)
optional LOCATED: verdict.items[0270903].class: LOCATED is not allowed for class 'optional'; allowed: ['required'] (app/README.md state/class matrix)
absent with tests and 0/5 mutants: verdict.items[0270902].evidence: OPTIONAL_ABSENT needs no tests, mutants, or oracle cases
'2026-12-04T12:27:16+0900': verdict.generated_at: not RFC 3339: '2026-12-04T12:27:16+0900'
'2026-11-30T00:00:00.5Z': accepted
'2026-11-30\n00:00:00': verdict.generated_at: not RFC 3339: '2026-11-30\n00:00:00'
'2026-11-30T00:00:00.1234567Z': verdict.generated_at: not RFC 3339: '2026-11-30T00:00:00.1234567Z'
'2026-02-30T00:00:00Z': verdict.generated_at: not ISO 8601: '2026-02-30T00:00:00Z'
'2026-11-30T00:00:00+24:00': verdict.generated_at: not RFC 3339: '2026-11-30T00:00:00+24:00'
~~~

## 5. Regeneration and hash-only comparison

`app/tests/test_prover.py:425` pins the v2.0 toy, `app/tests/test_web.py:719` pins the exact v1.1 serialization, and `app/tests/test_web.py:125` validates every recorded fixture against its source. The final regeneration used these commands in order for the proof and web pins. The application generator ran during FIX-8.

~~~sh
python3 tools/make_applications.py
PYTHONPATH=. python3 "$D/regenerate-proofs.py" "$D/historical-toy-final"
PYTHONPATH=. python3 app/web/make_fixtures.py
python3 "$D/compare-json.py"
~~~

The proof script below uses the public golden key for these artifacts. It rebuilt the F8 input from the six original SUT files in `15c6be1^` and verified their implementation digest against the recorded input before execution. The recorded seed was `5167751075441858358` and the verified digest was `272785dfccfe49ad4eb6fa4dad613ed0370477629307ec83d3a774ff7a0bf5f6`. The web generator derived the stale fixture after writing the new v1.1 source. `docs/evidence/replay-fallback-v1.1-verdict.json` was validated in the inventory. It has no current-engine test pin (`rg -n 'replay-fallback-v1.1' app tools`).

<details>
<summary>Proof regeneration script used for the three evidence sources</summary>

~~~python
"""Run from the worktree root with PYTHONPATH=."""
import json
import subprocess
import sys
from pathlib import Path

from app import prover as P
from app.tests import test_prover as T
from app.web.make_fixtures import GOLDEN_KEY

def write_proof(path, spec, sut, seed, sorted_keys=False):
    verdict = P.prove(spec, T.PARAMS, sut, seed=seed, reuse_key=GOLDEN_KEY)
    path.write_text(P.dumps(verdict) if sorted_keys else
                    json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path, verdict["summary"], flush=True)

toy = Path("examples/toy-sut")
write_proof(Path("app/tests/golden/toy-verdict.json"), T.REAL_SPEC, toy, 20241001)
write_proof(Path("docs/evidence/toy-v1.1-verdict.json"), P.load("data/spec/v1.1.json"),
            toy, 20241001, sorted_keys=True)

# The F8 card pins a recorded proof of the pre-correction SUT. Reconstruct those exact bytes.
source = "15c6be1^"
old_toy = Path(sys.argv[1])
old_toy.mkdir()
files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", source, str(toy)], text=True)
for name in files.splitlines():
    dest = old_toy / Path(name).relative_to(toy)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(subprocess.check_output(["git", "show", source + ":" + name]))
path = Path("docs/evidence/f8-toy-caught-verdict.json")
original = json.loads(subprocess.check_output(["git", "show", "HEAD:" + path.as_posix()]))
refs = [item["evidence"] for item in original["items"]]
impl = P.implementation_digest(P.implementation_files(old_toy))
assert {ev["implementation_hash"] for ev in refs} == {impl}
seeds = {ev["probe_seed"] for ev in refs}
assert len(seeds) == 1
print("F8 old toy implementation:", impl, "seed:", next(iter(seeds)), flush=True)
write_proof(path, T.REAL_SPEC, old_toy, seeds.pop())
~~~

</details>

The comparison script loaded `git show HEAD:<path>` and the new JSON for each generator output. Recursively, it omitted keys containing `hash` and the exact keys `attestation`, `recorded_sha256` and `generated_at`. It compared values and types, preserved list order, and independently compared the ordered row IDs, states and stale reasons in the stale fixture. Output from `python3 "$D/compare-json.py"` was

~~~text
HASH-ONLY app/tests/golden/toy-verdict.json
HASH-ONLY docs/evidence/toy-v1.1-verdict.json
HASH-ONLY docs/evidence/f8-toy-caught-verdict.json
IDENTICAL app/web/fixtures/pipeline.json
IDENTICAL app/web/fixtures/verdict-conformant.json
IDENTICAL app/web/fixtures/verdict-contract.json
IDENTICAL app/web/fixtures/verdict-empty.json
IDENTICAL app/web/fixtures/verdict-injection.json
IDENTICAL app/web/fixtures/verdict-mock-slice.json
HASH-ONLY app/web/fixtures/verdict-recorded-f8-caught.json
IDENTICAL app/web/fixtures/verdict-recorded-rehearsal.json
HASH-ONLY app/web/fixtures/verdict-recorded-toy-stale.json
stale fixture: 400 rows; 105 STALE; identical ordered IDs/states/reasons: True
HASH-ONLY app/web/fixtures/verdict-recorded-toy.json
NON-HASH
  data/spec/shinsei_envelope.schema.json
  $.$defs.application.properties.household.properties.children.items.properties.in_care
  $.$defs.application.properties.household.properties.children.items.properties.supported
  $.$defs.application.properties.household.properties.claimant.properties
  $.$defs.application.properties.household.properties.claimant.required
Application fixtures byte-identical: 20/20
Unexpected non-hash evidence differences: 0
~~~

The schema paths listed above are the intended FIX-8 shape changes. All six modified verdict artifacts differ only in excluded fingerprint fields. The application generator rewrote 20 byte-identical files. The web generator also validated its hand-written gloss file.

## 6. Final suite results

All six commands used a fresh temporary HOME. The two app suites also printed `PASS  contracts selftest, schema_version 1, 0 failure(s)`.

| Python | Command | Output |
|---|---|---|
| 3.15.2 | `HOME=$(mktemp -d) ./run.sh selftest` | `Ran 228 tests in 59.825s`, `FAILED (errors=2)` |
| 3.15.2 | `HOME=$(mktemp -d) python3 -m unittest discover -s oracle/tests` | `Ran 41 tests in 2.475s`, `OK` |
| 3.15.2 | `HOME=$(mktemp -d) python3 -m unittest discover -s tools -p 'test_*.py'` | `Ran 35 tests in 0.542s`, `OK (skipped=1)` |
| 3.9.6 | `HOME=$(mktemp -d) PYTHON=/usr/bin/python3 ./run.sh selftest` | `Ran 228 tests in 93.293s`, `FAILED (errors=2)` |
| 3.9.6 | `HOME=$(mktemp -d) /usr/bin/python3 -m unittest discover -s oracle/tests` | `Ran 41 tests in 3.010s`, `OK` |
| 3.9.6 | `HOME=$(mktemp -d) /usr/bin/python3 -m unittest discover -s tools -p 'test_*.py'` | `Ran 35 tests in 0.573s`, `OK (skipped=1)` |

### Seen, not touched

The baseline and both final `./run.sh selftest` executions returned the same two errors. Each traceback ends at `socket.bind` with `PermissionError: [Errno 1] Operation not permitted` while starting the existing HTTP server on `127.0.0.1`. The sandbox prevents a fully green app result in this worktree. All three fixes were exercised. The remaining unverified checks are the two live HTTP tests.

~~~text
ERROR: test_live_server_never_serves_through_a_symlink
ERROR: test_live_server_serves_card_and_fixtures_no_store
PermissionError: [Errno 1] Operation not permitted
~~~

`python3 -m unittest discover -s tools -p 'test_*.py' -v` identified the tools skip as `test_committed_json_matches_regeneration ... skipped 'openpyxl not importable (expected under an empty HOME)'`. The envelope generator and schema checks ran in both tools suites.

## 7. Final worktree

`git status --porcelain`

~~~text
 M app/README.md
 M app/contracts.py
 M app/prover.py
 M app/tests/golden/toy-verdict.json
 M app/tests/test_contracts.py
 M app/tests/test_prover.py
 M app/tests/test_prover_hardening.py
 M app/tests/test_web.py
 M app/web/fixtures/verdict-recorded-f8-caught.json
 M app/web/fixtures/verdict-recorded-toy-stale.json
 M app/web/fixtures/verdict-recorded-toy.json
 M app/web/make_fixtures.py
 M data/spec/shinsei_envelope.schema.json
 M docs/evidence/f8-toy-caught-verdict.json
 M docs/evidence/toy-v1.1-verdict.json
 M oracle/jidouteate.py
 M oracle/mutants.py
 M tools/make_applications.py
 M tools/test_envelope.py
?? FIXES.md
?? oracle/tests/test_intake_validation.py
~~~

## Round 2

The baseline was the uncommitted round-1 work on `review/dec4-code-fixes` at `b75940f7e835b09556356bee87ab434fbca00392`. The cross-family review and coordinator reproduced 342 STALE after adding a single `.DS_Store`. Transcripts for this round are under `R2=/private/tmp/tekigo-r2.Srau0Ggs`. `R1=/private/tmp/tekigo-fix.lPKmdTiZ` holds the original comparison and regeneration scripts.

### R2-1 · SUT fingerprints and worker copies

**Failing test first.** In `prover-red.log`, `ProverTests.test_ignored_artifacts_do_not_change_digest_or_stale_count` failed separately on each artifact. The expected digest started with `e6b548e1`. The three assertion failures reported digests starting with `6e90cbda` for `.DS_Store`, `b1e64247` for `.pytest_cache/x` and `e6b2e19c` for `.git/HEAD`.

**Change.** `app/prover.py:27` defines the six exact path components. `implementation_files` filters relative paths at `app/prover.py:259`. The digest and worker copy consume this same set of files at `app/prover.py:379` and `app/prover.py:292`. The Python scanner at `app/prover.py:180` skips the same paths so an ignored Python file cannot contribute a handler or parse error to a proof. `app/README.md:140` documents all six names and the inclusion of README files.

**Rerun.** `app/tests/test_prover.py:346` checks each artifact independently, then adds one line to a Python file and checks for `STALE / implementation changed`. The existing test at `app/tests/test_prover.py:238` also changes one return statement and verifies that invalidation runs no worker. Both passed. A separate proof checked presence from inside a worker, including nested path components. Its output was

~~~text
Nested path and worker copy check: six ignored paths absent, README.md present, unchanged digest, worker assertion PROVEN.
~~~

### R2-2 · Reject invalid timestamps at argument parsing

**Failing test first.** `ProverTests.test_generated_at_invalid_rejected_before_proof` raised `AssertionError: proof must not run` for each of `2026-12-05T10:00:00`, `2026-02-30T00:00:00Z`, the empty string, and `garbage` in `prover-red.log`.

**Change and rerun.** `app/contracts.py:283` factors the existing `TIMESTAMP_RE.fullmatch` and calendar validation into one function. The CLI calls it at `app/prover.py:557`, immediately after parsing and before loading inputs. The verdict contract calls it at `app/contracts.py:305`. The test at `app/tests/test_prover.py:325` passed for all four inputs, checking exit 2, a message naming the flag, no proof call and no output file. Separate CLI invocations against the real v1.1 spec and toy SUT produced

~~~text
python3 rc=2 elapsed=0.187s output_exists=False stderr=prove: --generated-at: not RFC 3339: '2026-12-05T10:00:00'
/usr/bin/python3 rc=2 elapsed=0.086s output_exists=False stderr=prove: --generated-at: not RFC 3339: '2026-12-05T10:00:00'
~~~

### R2-3 · Intake container validation

**Failing tests first.** `python3 -m unittest discover -s oracle/tests -p 'test_intake_validation.py' -v` ran 13 tests against the round-1 implementation. Subtests produced `FAILED (failures=2, errors=10)` in `intake-red.log`.

| Test | Pre-fix output |
|---|---|
| `test_household_must_be_present_and_a_dict` | `KeyError: 'household'` when missing. Null, list and string values raised `AttributeError` on `get`. |
| `test_children_must_be_present_and_a_list` | Missing and empty-object inputs reported `AssertionError: ValueError not raised`. Null raised `TypeError: 'NoneType' object is not iterable`. A string raised `TypeError: string indices must be integers, not 'str'`. |
| `test_children_elements_must_be_dicts` | All four inputs raised `TypeError`, including `TypeError: list indices must be integers or slices, not str`. |
| `test_claimant_must_be_a_dict` | Passed on round 1 for null, list and string claimants. Kept as a compatibility check. |

**Change and rerun.** `oracle/jidouteate.py:276` passes an absent household through the same field validation as a malformed one. `oracle/jidouteate.py:247` checks the household object, and `oracle/jidouteate.py:260` checks the children list and its entries. Errors name the field. All 13 focused tests passed, including the new shape cases at `oracle/tests/test_intake_validation.py:15`. The existing claimant check and the document rules continue to apply.

Both interpreters reran `PYTHONPATH=. <python> "$R1/intake-audit.py"`. Both transcripts matched the round-1 baseline byte for byte (`cmp` exit 0). Every committed fixture and case matched its expected result, including I16's hold for the missing `kakuninsho`.

~~~text
counts: {'fixtures': 20, 'intake_cases': 20, 'amount_cases': 62, 'payment_cases': 3, 'prover_households': 200, 'prover_check_probes': 2582}
strictness or expected issues: 0 []
~~~

### R2-4 · Restore the original CLI behavior

**Failing tests first.** `ProverTests.test_mark_stale_since_without_previous_proves_baseline_then_invalidates` printed `prove: --mark-stale needs --previous` and `AssertionError: 2 not found in (0, 1)`. `ProverTests.test_mark_stale_cli_does_not_retarget_municipality` reported `AssertionError: 1 != 0`. The default-general proof and implicit previous-municipality checks passed at baseline. Across R2-1, R2-2 and R2-4, the six focused methods produced `FAILED (failures=9)` before the change.

**Change and rerun.** Both requested scope reversions landed. At `app/prover.py:544` the CLI default is again `general`. At `app/prover.py:111` invalidation takes the municipality from the previous verdict for the fingerprint and row classes. The CLI target override and the assignment to the verdict's municipality are gone. The signed municipality fingerprint remains necessary to detect a change to the municipality on the previous evidence, as covered by the existing legacy-evidence test.

At `app/prover.py:575`, `--since X` with no saved verdict proves X before the mark-stale branch. With `--previous` the branch checks the supplied SUT and invalidates the live evidence directly (`app/prover.py:578`). FIX-7 needs those SUT bytes in either case. It needs neither a municipality override nor a requirement to supply a previous file. `app/README.md:174` distinguishes the two paths. The focused rerun, including the one-line source-change control, reported `Ran 7 tests in 1.737s`, `OK` in `prover-green.log`.

### Dec 5 runbook rehearsal

The Dec 5 build was unavailable in this worktree. The rehearsal used a temporary copy of `examples/toy-sut` named `jidou-kit`, the current engine, and a fresh key outside the SUT. These are the prover commands from `pitch/DAY-PLAN.md` and the diff command from `docs/DEMO-SCRIPT.md`, executed in the scratch checkout. The `verdict-latest.json` path below belongs to that checkout.

~~~sh
./run.sh prove --spec v1.1 --sut jidou-kit --reuse-key-file $KEY --out /tmp/v11.json
./run.sh diff v1.1 v2.0
./run.sh prove --spec v2.0 --sut jidou-kit --previous /tmp/v11.json --since v1.1 --mark-stale \
  --reuse-key-file $KEY --out app/web/fixtures/verdict-latest.json
./run.sh prove --spec v2.0 --sut jidou-kit --previous /tmp/v11.json --since v1.1 \
  --reuse-key-file $KEY --out app/web/fixtures/verdict-latest.json
~~~

The diff exited 0 and reported 386 source rows, 406 target rows, 65 added and 45 removed. Each prover command wrote its verdict and returned 1 for the nonconformant toy. The v1.1 verdict had 342 rows and 3 PROVEN. The revision card had 400 rows and 105 STALE. The v2.0 re-proof had 354 rows, 4 PROVEN and 237 carried forward.

An edit outside the FIX lane added a fingerprint guard to `pitch/DAY-PLAN.md` after the initial status check. The lane preserved that edit and executed the additional command verbatim in the rehearsal. It exited 0 and printed `jidou-kit unchanged since v1.1 proof`.

~~~sh
python3 -c "import json,sys;from pathlib import Path;from app import prover as P;h=P.implementation_digest(P.implementation_files(Path('jidou-kit').resolve()));o={i['evidence'].get('implementation_hash') for i in json.load(open('/tmp/v11.json'))['items']}-{None};print('jidou-kit unchanged since v1.1 proof' if o=={h} else 'jidou-kit CHANGED since v1.1 proof: re-run the v1.1 proof before --mark-stale')"
~~~

The R2-1 controls below used that same toy and a saved v1.1 verdict against v2.0. Each row applies one independent change. The last column compares the ordered triples of ID, state and stale reason against the clean card.

~~~text
unchanged: same_digest=True rows=400 STALE=105 implementation_changed=0 same_ids_states_reasons=True
.DS_Store: same_digest=True rows=400 STALE=105 implementation_changed=0 same_ids_states_reasons=True
.pytest_cache/x: same_digest=True rows=400 STALE=105 implementation_changed=0 same_ids_states_reasons=True
.git/HEAD: same_digest=True rows=400 STALE=105 implementation_changed=0 same_ids_states_reasons=True
README.md edit: same_digest=False rows=400 STALE=342 implementation_changed=237 same_ids_states_reasons=False
.py edit: same_digest=False rows=400 STALE=342 implementation_changed=237 same_ids_states_reasons=False
~~~

The demo script uses the shorthands `prove --spec v2.0 --previous <v1.1 verdict> --mark-stale` and `prove --spec v2.0 --since v1.1`. The following complete commands exercised each shorthand, then exercised the restored R2-4 baseline path. Each returned 1 and wrote evidence. The two mark-stale commands matched the runbook card's ordered IDs, states and reasons across all 400 rows. The re-proof matched those same fields on the 354-row v2.0 verdict.

~~~sh
./run.sh prove --spec v2.0 --sut jidou-kit --previous out/v11.json --mark-stale --reuse-key-file operator.key --out out/previous-no-since.json
./run.sh prove --spec v2.0 --since v1.1 --sut jidou-kit --reuse-key-file operator.key --out out/since-alone.json
./run.sh prove --spec v2.0 --since v1.1 --mark-stale --sut jidou-kit --reuse-key-file operator.key --out out/since-mark-stale-no-previous.json
~~~

### Regeneration comparison

The round-1 generators and comparator ran in the §5 order. The historical F8 seed and verified SUT digest were the same as in §5.

~~~sh
python3 tools/make_applications.py
PYTHONPATH=. python3 "$R1/regenerate-proofs.py" "$R2/historical-toy"
PYTHONPATH=. python3 app/web/make_fixtures.py
python3 "$R1/compare-json.py"
~~~

The comparator exited 0 against `b75940f`. Its output was byte-identical to the round-1 comparison transcript.

~~~text
HASH-ONLY app/tests/golden/toy-verdict.json
HASH-ONLY docs/evidence/toy-v1.1-verdict.json
HASH-ONLY docs/evidence/f8-toy-caught-verdict.json
IDENTICAL app/web/fixtures/pipeline.json
IDENTICAL app/web/fixtures/verdict-conformant.json
IDENTICAL app/web/fixtures/verdict-contract.json
IDENTICAL app/web/fixtures/verdict-empty.json
IDENTICAL app/web/fixtures/verdict-injection.json
IDENTICAL app/web/fixtures/verdict-mock-slice.json
HASH-ONLY app/web/fixtures/verdict-recorded-f8-caught.json
IDENTICAL app/web/fixtures/verdict-recorded-rehearsal.json
HASH-ONLY app/web/fixtures/verdict-recorded-toy-stale.json
stale fixture: 400 rows; 105 STALE; identical ordered IDs/states/reasons: True
HASH-ONLY app/web/fixtures/verdict-recorded-toy.json
NON-HASH
  data/spec/shinsei_envelope.schema.json
  $.$defs.application.properties.household.properties.children.items.properties.in_care
  $.$defs.application.properties.household.properties.children.items.properties.supported
  $.$defs.application.properties.household.properties.claimant.properties
  $.$defs.application.properties.household.properties.claimant.required
Application fixtures byte-identical: 20/20
Unexpected non-hash evidence differences: 0
~~~

A second comparison against the **uncommitted round-1 outputs** checked exact JSON types, keys, list lengths and values. Six files changed. The only differing fields were `attestation`, `engine_hash`, `evidence_hash`, `inputs_hash` and `recorded_sha256`. The schema was byte-identical to round 1. `python3 -m app.web.make_fixtures --check` and `python3 tools/make_applications.py --check` both exited 0.

### Suite results

Each command used its own empty temporary home directory. The app command ran the contract selftest followed by unittest discovery. The oracle and tools commands were `<python> -m unittest discover -s oracle/tests` and `<python> -m unittest discover -s tools -p 'test_*.py' -v`.

| Interpreter | Suite | Result |
|---|---|---|
| Python 3.15.2 | `./run.sh selftest` | Contract selftest passed. 231 app tests in 60.409s, 229 passed, 2 socket-bind errors. |
| Python 3.15.2 | Oracle | 45 tests passed in 2.562s. |
| Python 3.15.2 | Tools | 35 tests in 0.656s, 34 passed, 1 skipped. |
| Python 3.9.6 | Oracle | 45 tests passed in 3.083s. |
| Python 3.9.6 | Tools | 35 tests in 0.791s, 34 passed, 1 skipped. |
| Python 3.9.6 | `PYTHON=/usr/bin/python3 ./run.sh selftest` | Contract selftest passed. Final run: 231 app tests in 90.595s, 229 passed, 2 socket-bind errors. |

Both final app runs exited 1. In each, `test_live_server_never_serves_through_a_symlink` and `test_live_server_serves_card_and_fixtures_no_store` reached `socket.bind(self.server_address)` and raised `PermissionError: [Errno 1] Operation not permitted`. These two HTTP checks remain unverified here. The tools skip on each interpreter was `test_committed_json_matches_regeneration`, with reason `openpyxl not importable (expected under an empty HOME)`.

The first two Python 3.9 app runs (`app-39.log`, `app-39-repeat.log`) each had a third error. `test_timeout_is_unverified` reached the existing `os.killpg` cleanup at `app/prover.py:322` and raised `PermissionError: [Errno 1] Operation not permitted`. Its isolated rerun passed in 0.367s. The subsequent full suite in `app-39-only.log` also passed this test. The socket errors above were the only errors in that final run.

The independent reviewer cleared the integrated code and generated artifacts. `git diff --check` passed. The changes remain uncommitted on the original branch and base. The FIX lane's documentation changes are confined to `FIXES.md` and `app/README.md`.
