<!-- TK-8 review (Full-stack Engineer, claude-opus-5-5), branch NVM-305 @ b469e33, reviewed main @ 8a29158; copied verbatim by the board -->
# TK-8 review: prover (TK-4) + oracle (TK-2), as merged on `main` @ `8a29158455d1d087b91f5409c60cde8eb2a2ab6e`

Reviewer: Full-stack Engineer (Claude Opus 5.5, Anthropic). **TK-4 (codex-written): cross-family review.**
**TK-2 (claude-written): same-family review.** Weight F8, F13 and F14 accordingly, because a same-family reviewer
tends to share the author's blind spots. A different family should re-read `oracle/` before anyone leans on
"the oracle is right".

This was a read-only review. No repo file changed except this one. Every reproduction ran against a scratch SUT
in `/tmp/tk8/` or a `git archive 8a29158` copy, never this checkout.
Baseline, offline: `HOME=$(mktemp -d) python3 -m unittest discover -s app/tests -t .` → **152 OK**;
`HOME=$(mktemp -d) python3 -m unittest discover -s oracle/tests` → **30 OK** (Python 3.15.2).

Each finding gives **Repro** (did I reproduce it: yes/no) before any judgement, then the exact failing input.

## Severity table

| # | Sev | Repro | Area | One line |
|---|---|---|---|---|
| F1 | **CRITICAL** | **yes** | TK-4 worker | The SUT can write the worker's report itself. `amount()` returning `-1` gets `PROVEN 9/9`, `oracle_cases 999` |
| F2 | **HIGH** | **yes** | TK-4 mutants + PYTHONPATH | Tests with no behavioural assertion (one identity tripwire) kill every mutant. The SUT may import the reference oracle. Result: `PROVEN 9/9` |
| F3 | **HIGH** | **yes** | TK-4 incremental | `implementation_hash` covers `.py` source text only. Data files and `__pycache__` bytecode that actually run are unhashed, so a wrong SUT keeps a byte-identical `PROVEN` |
| F4 | **HIGH** | **yes** | TK-4 `--mark-stale` | `invalidate()` never adds IDs that are new in the target spec. v1.1 → v2.0 leaves **24 required v2.0 IDs with no row**, and `conformant: true` is reachable |
| F5 | MEDIUM | **yes** | board fix `8a29158` | `"tests" in p.parts` tests the *absolute* path. A checkout under any `…/tests/…` drops every `oracle/*.py` from `engine_hash` |
| F6 | MEDIUM | **yes** | board fix `8a29158` | Code the worker runs can change with `engine_hash` unchanged: engine edits mid-run go undetected, and the worker's `sys.path` puts `app/` ahead of the stdlib |
| F7 | MEDIUM | **yes** | TK-4 `--previous` | A hand-made previous Verdict with a recomputed `inputs_hash` is carried forward as `PROVEN` without anything running |
| F8 | MEDIUM | **yes** (behaviour) | TK-2 oracle *(same-family)* | The oracle also requires `in_care` for a 兄姉等, which the statute it quotes does not. Supported S19 living apart: 20,000 instead of 40,000 |
| F9 | MEDIUM | **yes** | TK-4 probes | The probe set is fixed and public: 8 dates, a fixed seed, TK-2's tables. A SUT that is correct only in probed months is `PROVEN` while paying 0 yen in Jun 2025 |
| F10 | LOW | **yes** | TK-4 → NVM-313 | The prover emits `optional`+`MISSING`, `required`+`LOCATED` for `kind: code` with no assertion, and `na`+`FORBIDDEN_PRESENT` |
| F11 | LOW | **yes** | TK-4 oracle compare | The `type()` check is top-level only. `[2.0, 4.0, …]` floats are `PROVEN` for `payment_months` |
| F12 | LOW | **yes** | TK-4 tests mode | With several cited tests, only one has to call the mapped function. A `pass` test is accepted |
| F13 | LOW | **yes** | TK-4 `--mark-stale` | A synthetic whitelist violation becomes `STALE` / "removed from target spec", even when the spec is identical |
| F14 | LOW | **yes** | TK-2 mutants *(same-family)* | On v2.0 no income-limit mutant targets a required ID, so `0270201`'s `PROVEN` never tests its tests against pre-reform income bugs |
| F15 | LOW | **yes** | TK-2 docstring *(same-family)* | "twins share a birth date and a rate" is false after the reform (10,000 / 30,000). The law output looks right; the comment is wrong |
| F16 | LOW | no (inspection) | board fix `8a29158` | Interpreter, stdlib and `site` `.pth` files are not in `engine_hash` |

### Checked, not reproduced (the prover fails closed here)

| Vector | Repro | Result |
|---|---|---|
| Mutant that never applies counted as killed | no | Applicability is decided on the oracle side (`_prover_worker.py:120-127`). `not_applicable` is excluded, and zero applicable mutants is not `PROVEN` (`prover.py:323-329`) |
| Test calls the function through an alias captured before the patch (`_alias = amount`) | no | `target_calls == 0` → `survived` → `MISSING 0/9`. Fails closed |
| Free-floating comment citation / citation on a non-adjacent line | no | Citations are function-scoped (`prover.py:124-129`), covered by `test_comment_only_citation_cannot_prove` |
| Board fix changed behaviour | no | Non-hash fields of the golden are identical across `8a29158^` → `8a29158` (stripped every `*_hash` key and compared) |

## Top 3

### 1. F1 (CRITICAL): the SUT writes the prover's report

`prover.py:186-208` parses whatever arrives on the worker's stdout fd. The worker imports and runs the SUT in the
same interpreter (`_prover_worker.py:147-152`), and `redirect_stdout` (`:151`) only swaps `sys.stdout`, not fd 1.
`sys.argv` tells the SUT which mode is running (`prover.py:183-184`). So SUT code can `os.write(1, <a valid
worker Verdict>)` and `os._exit(0)` before the real report is printed (`_prover_worker.py:160`). The forged
report passes `validate_verdict`, and its `worker_report` is trusted field by field (`prover.py:305-327`).

**Exact failing input**: `/tmp/tk8/poc1`, mapping `0270201 → intake.py:amount`, `oracle_method: monthly_amount`:

```python
# intake.py, module level
if sys.argv and sys.argv[0].endswith("_prover_worker.py"):
    mode = sys.argv[5]   # tests | oracle | mutant
    report = {"tests": {"tests_run":1,"failures":0,"errors":0,"skipped":0,"expected_failures":0,
                        "unexpected_successes":0,"target_calls":1},
              "oracle": {"oracle_cases":999,"oracle_excluded":0,"oracle_mismatches":0},
              "mutant": {"mutation":"killed","applied":True, ...}}[mode]
    os.write(1, json.dumps(<one-item worker Verdict carrying report>).encode()); os._exit(0)

# 機能ID: 0270201
def amount(household, as_of):
    return -1
```

The test (`assertEqual(intake.amount({}, "2024-10-15"), 12345)`) fails whenever it actually runs.
`prove(v2.0, params, poc1, count=2)` → **`0270201 PROVEN required, killed 9/9, oracle_cases 999`**.

The same channel reaches every state. Patching `unittest.TestResult`, `oracle.jidouteate.Oracle` methods, or
the engine files on disk (F6) are equivalent. `app/README.md` says the guard is "not an OS sandbox for hostile
code", but that caveat is about *network*. It doesn't warn that **the verdict itself is SUT-controlled**, and
the builder lanes are agents optimising to pass this prover. **Fix direction:** send the report over a
private pipe fd (`pass_fds`), with a per-run nonce the SUT never sees. Take counts and traces from a parent-side
runner, not from the SUT's interpreter. Run hostile SUTs in an OS-level sandbox, and say plainly in the
README/CLAIMS that `PROVEN` assumes a non-adversarial SUT until then.

### 2. F2 (HIGH): "every sabotage mutant killed" can be met without asserting anything about behaviour

A kill needs `applied and failures > 0 and errors == 0` (`_prover_worker.py:134-138`). The replacement is always
named `sabotage` (`:129-133`), so any check on identity fails under every mutant. Separately, the worker
puts the prover `ROOT` on `PYTHONPATH` (`prover.py:182`), so a SUT can `from oracle.jidouteate import ORACLE`.
The committed toy does exactly that (`examples/toy-sut/intake.py:6`). The oracle comparison then matches by
construction.

**Exact failing input**: `/tmp/tk8/poc2`, with the same mapping as F1:

```python
# intake.py
from oracle.jidouteate import ORACLE
# 機能ID: 0270201
def amount(household, as_of):
    return ORACLE.monthly_amount(household, as_of)

# test_intake.py
class IntakeTests(unittest.TestCase):
    # 機能ID: 0270201
    def test_amount(self):
        intake.amount({"children": []}, "2024-10-15")        # no assertion on the result
        self.assertEqual(intake.amount.__name__, "amount")    # tripwire
```

→ **`0270201 PROVEN 9/9`**, with no independent implementation and no behavioural test. Reusing
`oracle.cases.AMOUNT_CASES` as the test expectations (as the toy does) gives the same result legitimately:
`oracle/tests/test_mutants.py` already guarantees those tables kill every mutant, whatever the SUT's own test
quality. **Fix direction:** keep `ROOT` off the SUT's import path (pass the oracle in privately), give the
replacement the original `__name__`/`__qualname__`/`__module__`/`__wrapped__`, and require that the failing
test asserted on a value the target returned. Record in `CLAIMS.md` that the toy is an adapter over the oracle,
so its 4 `PROVEN` rows prove the plumbing, not an implementation.

### 3. F4 (HIGH): `--mark-stale` silently drops every ID the new revision adds

`invalidate()` (`prover.py:66-83`) loops only over `previous["items"]`. IDs that exist only in the target spec
get no row, and `summary = summarize(items)` (`:82`) treats the set it was given as complete. This is the
maintenance path the pitch is built on ("re-prove only the IDs that changed").

**Exact failing input (synthetic)**: previous = `prove(spec({"0270901": "required"}, version="v1.1"), …)`,
which is `LOCATED`. New spec = `spec({"0270901": "required", "0270902": "required"})` (helper from
`app/tests/test_prover.py:21`). `invalidate(previous, new, params)` → items `[("0270901", "LOCATED")]`,
**`conformant: True`**, and `0270902` is required with no row. The CLI exits 0 (`prover.py:423`).
**Real data:** `invalidate(prove(v1.1, toy), v2.0)` has 342 rows against 354 for a fresh v2.0 prove, and
**24 v2.0-required IDs are absent**: `0270387 0270388 0270394 0270395 0270396 0270398 0270400 0270409 …`.
**Fix direction:** emit `MISSING`/`OPTIONAL_ABSENT` (or `STALE: "new in target spec"`) for every
`reqs - previous` ID with a mappable class.

## The other findings

**F3 (HIGH, Repro yes)**: `scan()` hashes `*.py` source text and skips `__pycache__` (`prover.py:102-111`).
`implementation_hash = digest({files, mapping})` (`:241`), and reuse needs only `inputs_hash` equality
(`:269-273`). Two failing inputs:
(a) `/tmp/tk8/poc3`: `amount` returns `ORACLE.monthly_amount(...) * json.load("rates.json")["multiplier"]`.
Run 1 with `multiplier 1` → `PROVEN`. Change `rates.json` to `2`, then `prove(..., previous=run1)` →
**`PROVEN`, byte-identical carried row**. A fresh run gives `MISSING`.
(b) `/tmp/tk8/poc3b`: `intake.py` is honest and untouched. `py_compile(evil_src.py → __pycache__/intake.cpython-315.pyc,
UNCHECKED_HASH)` with a body of `return 0` → with `--previous`, **`PROVEN`, same `implementation_hash`**. Fresh,
the *executed* code is the pyc and the row goes `MISSING`, while the evidence still names `intake.py`. `-B`
and `PYTHONDONTWRITEBYTECODE` stop *writing* bytecode, not *reading* it. **Fix:** hash every file under the SUT
(excluding nothing), or copy only `.py` files into a fresh temp tree and run from there.

**F5 (MEDIUM, Repro yes)**: on the board fix's own completeness question.
`engine_files()` filters with `"tests" not in p.parts` (`prover.py:222`), and `p` is absolute. In a
`git archive 8a29158` copy at `/tmp/tk8/tests/tekigo`, `engine_files()` → only the 5 `app/` files. Deleting
`"sibling_cap_21"` from `oracle/mutants.py` there leaves **`engine_hash` unchanged**. `test_golden` and
`test_engine_files_are_only_what_the_prover_executes` fail there (2 failures out of 45). In `/tmp/tk8/ok/tekigo`,
all 45 pass. A CI runner whose workspace path contains `tests` would fingerprint without the oracle.
**Fix:** `"tests" not in p.relative_to(ROOT).parts`.

**F6 (MEDIUM, Repro yes)**: for the list as it stands at a normal path, my answer is **complete for what the
prover imports from the repo today**. I dumped `sys.modules` in the parent and inside a worker. From `ROOT`,
the parent loads `app/{__init__,contracts,prover}.py` and `oracle/{__init__,jidouteate,mutants}.py`. The worker
loads `app/{__init__,_prover_worker,contracts}.py`, `app/guard/sitecustomize.py` and
`oracle/{__init__,cases,jidouteate,mutants}.py`. Both sets equal the 9 hashed files. **But** executed code can
still change with `engine_hash` unchanged, in two ways:
(a) `engine_hash` is computed once (`prover.py:242`), and the end-of-run check rescans only the SUT
(`:361-362`). `/tmp/tk8/poc9`: a test appends `AMOUNT_CASES = []` to `ROOT/oracle/cases.py` mid-run → the row
is still `OPTIONAL_DECLARED`, `UNVERIFIED = 0`, and the stored hash describes an engine that no longer exists.
NVM-313 is mutating the shared workspace concurrently, so this isn't hypothetical for a prove run there.
(b) The worker runs as a script (`prover.py:183`), so `sys.path[1] = ROOT/app`, ahead of the stdlib (observed
`path=['/private/tmp/tk8/poc5', '…/app', '…/app/guard', ROOT, stdlib…]`). In the archive copy, an unhashed
`app/random.py` was **executed inside the worker** (marker written from `_prover_worker.py`), and
`engine_files()` doesn't list it. **Fix:** rehash the engine at the end of `prove()` and fail every row
`UNVERIFIED` on a mismatch, and run the worker with `-I`/`-P` or `-m app._prover_worker`. The regression test
should assert that the worker's `ROOT` modules ⊆ `engine_files()`, not just three named exclusions.

**F7 (MEDIUM, Repro yes)**: `previous` is validated for shape only (`prover.py:246-250`). Reuse trusts
`state` + `inputs_hash`, and `evidence_hash` is never rechecked. `/tmp/tk8/poc6`: `amount` returns `-1` → honest
run `MISSING`. Take that verdict, set the row to `PROVEN`, `mutants 9/9`, citations/tests, and `inputs_hash =
digest({basis, implementation, engine, "general", 2, params})` (all public). Then `prove(..., previous=forged)`
→ **`PROVEN 9/9`**, with nothing run. The README admits "not signed attestations", but the CLI still accepts a
vendor-supplied `--previous`. **Fix:** HMAC with an operator key held outside the SUT, or document that
`--previous` must come from the operator's own store.

**F8 (MEDIUM, Repro yes on behaviour; legal call PLAUSIBLE, same-family)**: `Oracle.counted()` skips any child
with `in_care` false *before* checking `sibling_counts()` (`oracle/jidouteate.py:136`). The repo's own quote for
`third_child_sibling_age_cap` (第6条第2項第2号, e-Gov 20241001 revision) defines the counted 兄姉等 as
「個人受給資格者によつて監護に相当する日常生活上の世話及び必要な保護並びにその生計費の相当部分の負担が行われている者」.
That is the `supported` flag, not 監護・生計同一. Input: `hh("B", ("2005-06-10", {"supported": True,
"in_care": False}), "2008-06-10", "2017-05-10")` on `2024-10-15` → **20,000**. With `in_care` left at its
default, the result is **40,000**. The generator produces this combination (`in_care` false ~5%, `supported`
~60%), so every SUT is measured against it. I didn't fetch the 内閣府令 the statute delegates to, so the
legal call is **UNVERIFIED** by me. It needs a legal reader and, ideally, a non-Claude reviewer.

**F9 (MEDIUM, Repro yes)**: the probes are 8 fixed dates (`_prover_worker.py:34-35`), TK-2's tables, and
seed `20241001` (`oracle/jidouteate.py:255`). `/tmp/tk8/poc7`: `amount` returns the oracle answer if `as_of[:7]`
is in the probe or table months, else 0. Tests use the hand tables → **`PROVEN 9/9`**. For household
`hh("X","2017-05-10")` on `2025-06-15`, the SUT gives **0**; the oracle gives **10,000**. The README says
"sampled evidence", but a sample the SUT can read isn't a sample. **Fix:** draw the dates and seed per run
from an operator nonce, and record them in the evidence.

**F10 (LOW, Repro yes, for NVM-313, not duplicated)**: these are combinations the prover *emits* today.
(a) `optional` + `MISSING`: `optional` class with a failing test → `MISSING`, "cited tests failed…"
(`prover.py:305-308`; MISSING is defined as ◎-only).
(b) `required` + `LOCATED` from `kind: code` with a test that asserts nothing (`:311-312`). `LOCATED` is
specified as route/screen plus a smoke test.
(c) `na` + `FORBIDDEN_PRESENT` (`:278-280`).
NVM-313's validator will reject or relabel some of these, so the prover needs a matching change in the same
wave or it starts failing its own `validate_verdict`.

**F11 (LOW, Repro yes)**: `type(actual) is not type(expected)` applies only at the top level
(`_prover_worker.py:116`). `/tmp/tk8/poc8`: `months()` returns `[float(m) for m in …]` → **`0270304 PROVEN
2/2`**. The same applies to nested `1` vs `True` in `explain` rows. **Fix:** compare canonical JSON with
types, recursively.

**F12 (LOW, Repro yes)**: `target_calls` is summed over all cited tests (`_prover_worker.py:73-88`,
`prover.py:307`). `/tmp/tk8/poc11`: tests `[test_a (calls), test_b (pass)]` → `OPTIONAL_DECLARED`. The README
says "Cited tests must execute the mapped function". **Fix:** count calls per test.

**F13 (LOW, Repro yes)**: `invalidate()` marks any ID not in the spec as `STALE: removed from target spec`
(`prover.py:75`), including synthetic `9999999` rows. A SUT with an unmapped `handle_export`, invalidated against
the *same* spec → `('9999999', 'STALE', 'forbidden', 'removed from target spec')`. It's still non-conformant,
but the card would say "re-prove" instead of "remove this handler". **Fix:** skip rows with `synthetic_id`.

**F14 (LOW, Repro yes, same-family)**: `MUTANTS` attributes every income-limit mutant only to `0270212`/`0270284`
(`oracle/mutants.py:229-234`). In v2.0, `0270212` has no row (removed) and `0270284` is optional (golden:
`OPTIONAL_ABSENT`). `monthly_amount` for `0270201` covers pre-reform income logic and is probed on pre-reform
dates, but its 9 mutants include none of these. The oracle comparison still catches a SUT income bug. What's
missing is any check that the tests would catch one.

**F15 (LOW, Repro yes, same-family)**: the docstring at `oracle/jidouteate.py:35` says "twins share a birth date
and a rate". `hh("T","2017-05-10","2020-01-05","2020-01-05")` on `2024-10-15` → ranks 1/2/3 = 10,000 / 10,000
/ 30,000. Under 第6条 that looks correct; only the comment is wrong.

**F16 (LOW, Repro no, inspection)**: the worker runs `sys.executable` (`prover.py:183`). Interpreter version,
stdlib and site `.pth` files are not part of `engine_hash`. The lane rule says 3.9+, and this machine's
`python3` is 3.15.2. Put `sys.version` and `sys.executable` into `engine_hash`.

## Board-fix verdict (`8a29158`)

Narrowing the hash scope is right, and the golden really has 0 non-hash differences (verified). Is the
list complete? **For in-repo modules at a normal checkout path, yes**: the hashed set equals the `ROOT`
modules loaded in both the parent and the worker. **Can executed code change with `engine_hash` unchanged? Yes,
in four reproducible ways:** a checkout path containing `tests` (F5), an edit mid-run (F6a), an unhashed
`app/<stdlib-name>.py` shadowing the stdlib through the worker's script-dir `sys.path` (F6b), and the
interpreter/stdlib (F16, inspection only). F5 is a one-line fix. F6 needs a final rehash plus `-I`/`-P`.
