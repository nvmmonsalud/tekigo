# REVIEW · FIX-7/8/9 on main @ b75940f (uncommitted) · 2026-12-04

> Reviewed round 1 (uncommitted, on b75940f). Its HIGH (junk files flip --mark-stale) and both MEDIUMs were fixed in round 2; see DEC4-fix-7-8-9.md "Round 2". Copied verbatim by the board.

**Verdict: MERGE WITH FIXES.** The three exploits stay closed and nothing valid regressed, but FIX-7 now flips every carried row to STALE when any non-code file (`.DS_Store`, `.pytest_cache`, README) appears or changes in the SUT dir between the v1.1 proof and `--mark-stale`: one Finder window on `jidou-kit/` turns the 105-STALE card into 342-STALE.

Scratch: `T=/tmp/tekigo-rev.9F9hBQ` (`mktemp -d`), `T/sut` = copy of `examples/toy-sut`, `T/key` = 32 random bytes. Python 3.15.2 unless marked; 3.9.6 = `/usr/bin/python3`. 3.14 not run by me.

## 1. Severity table

| Severity | File:line | Reproduced | Finding |
|---|---|---|---|
| CRITICAL | — | — | None. 確認書 trigger unchanged: old (b75940f) vs new `required_documents` on 9,000 generated household×date pairs + 20 `INTAKE_CASES` → 0 differences, `kakuninsho` required in 219 of them both ways. `document_needed` / `has_counted_older_sibling` / `params/` are not in the diff. |
| HIGH | `app/prover.py:255-266` (used by `invalidate`, `:116`) | true | **False STALE from non-code files in the SUT dir.** `implementation_files` hashes every file except `__pycache__`. After the v1.1 proof, adding an empty `.DS_Store`, a `.pytest_cache/`, a `.git/`, or appending one line to `README.md` gives `STALE=342` (was 105); the 237 extra rows carry `implementation changed`, including every OPTIONAL_ABSENT and MISSING row. Before the fix `--mark-stale` ignored the SUT, so this is new on-stage behaviour. Evidence in §4. |
| MEDIUM | `app/prover.py:529-533` + `app/contracts.py:291` | true | **`--generated-at` is rejected only after the whole proof has run.** Naive (`2026-12-05T10:00:00`, also `datetime.now().isoformat()`), date-only, space-separated, minute-precision, and on 3.11+ `+0900` were accepted at b75940f and are now rejected; the check sits in `validate_verdict` at the end of `prove()`, so the run is spent and no file is written. `python3 -m app.prover --spec v1.1 --sut $T/sut --reuse-key-file $T/key --generated-at 2026-12-05T10:00:00 --out $T/x.json` → `prove: verdict.generated_at: not RFC 3339: '2026-12-05T10:00:00'`, `x.json` absent. Safe forms: omit the flag, `…Z`, `…+09:00`. |
| MEDIUM | `oracle/jidouteate.py:258` (and `:226`, `:136`) | true | **FIX-8 still open: a household with no `children` key returns `accept`.** I16 (expected `hold / ['kakuninsho']`) with `children` deleted → `{'status': 'accept', 'missing': []}`; same before the fix. The schema requires `children`; the oracle defaults it to `[]`, the same class of defect as the missing `employee` that FIX-8 closed. |
| LOW | `oracle/jidouteate.py:241,256` | true | Missing or mis-keyed reference year still accepts: I12 with `jan1_resident_here = {}` or `{" 2024": false}` → `accept` (expected `hold / ['income_certificate']`). Missing year is by design (16 of 20 fixtures omit it); the mis-keyed year passes the schema too (`additionalProperties: boolean`, no key pattern). |
| LOW | `oracle/jidouteate.py:246-271` | true | Malformed input raises four exception types, not one: `children: {…}` → `TypeError`, `children: None` → `TypeError`, no `household` → `KeyError`, `household: []` → `AttributeError`. None returns `accept`, but a caller that catches `ValueError` crashes. |
| LOW | `tools/make_applications.py:102`, `docs/contracts/SHINSEI-ENVELOPE.md` | true | Contract tightened without a doc change: `claimant: {}` was schema-valid at b75940f (`{"type":"object"}`) and returned a result; it now fails the schema and raises. SHINSEI-ENVELOPE.md does not state that `employee` and `jan1_resident_here` are required. No tracked JSON is affected (185 household objects scanned, 0 newly invalid). |
| LOW | `app/contracts.py:31-34` | true | "Identical on 3.9 and 3.14" is not exact: `2026-12-05T24:00:00Z` → rejected on 3.9.6, accepted on 3.15.2 (same as before the fix). |
| LOW | `oracle/tests/test_intake_validation.py:67-79` | true | Mutants are sound but thin. Each new mutant accepts exactly its own malformed input, is raised on by the reference with the matching message, and equals the oracle on all 20 valid cases. But the test asserts bare `ValueError` (no message), and no mutant covers the `employee`, child-flag, missing-`submitted` or missing-residence-map branches. Neither mutant is in the prover's `MUTANTS` registry (still 24), so proof counts are unaffected. |
| LOW | `app/prover.py:128-130` | true | Not a regression: a mapped ID absent from the target spec goes `FORBIDDEN_PRESENT → STALE "removed from target spec"` even with identical spec and SUT (`0270410` on v1.1→v1.1). Same code at b75940f; explains `FP 2 → 1` in §4. |
| LOW (scope) | `app/prover.py:104,545,569-573,159` | true (by diff) | Changes beyond FIX-7: (a) `--mark-stale --since X` without `--previous` now exits 2 (it used to prove X first); (b) `--municipality` default is now `None`, and on `--mark-stale` an explicit value re-targets the verdict's `municipality_type` and classes (new feature); (c) `invalidate()` 4th positional changed from `reuse_key` to `sut` (all in-repo callers updated); (d) three new evidence fields on every row (`household_count_hash`, `municipality_hash`, `law_inputs_hash`). The DAY-PLAN commands are unaffected (§4). |

Checked and clean (all reproduced, outputs in §4 or below):

- FIX-7 false STALE: relative vs absolute `--sut`, cwd `/`, symlinked SUT path, trailing slash, other `HOME`, `TZ`/`SOURCE_DATE_EPOCH`, `touch` on every file, `__pycache__/*.pyc`, empty subdirectory, 3.9.6 marking a 3.15.2 verdict, explicit `--municipality general`, `--households 24`, `--seed`/`--timeout`/`--generated-at` → all `STALE=105`.
- FIX-7 still open: none found. One-line edit to `intake.py` → `STALE=342`, 0 PROVEN. Same-spec (v1.1→v1.1) with the edited SUT → `STALE 342`, 0 PROVEN; with the unchanged SUT → PROVEN 3 carried. Byte-identical copy in another directory is carried (content hash, by design). `/nonexistent` and a file → exit 2. Empty dir → all STALE. Symlink to `/etc/hosts` inside the SUT → exit 2. No `--reuse-key-file` → unchanged rows `UNVERIFIED 237`, 0 PROVEN. Synthetic and `FORBIDDEN_PRESENT` rows go STALE with the rest. Law-file edit outside any row's `law_basis` on same spec → 7 rows `law inputs changed`, 0 PROVEN. The file set hashed is the file set copied to the worker (`prover.py:293`), so there is no executed-but-unhashed SUT file.
- FIX-8 valid input: 0 differences on 9,020 valid inputs; the prover's generator (`jidouteate.py:300-313`) and `oracle/cases.py:49` always emit both claimant fields as real booleans.
- FIX-9 producers: `prover.py:426,459,475` never give PROVEN/LOCATED to `optional` and never attach tests to OPTIONAL_ABSENT; `invalidate` adds OPTIONAL_ABSENT with empty evidence (`:153`); the worker emits `UNVERIFIED/required` with `+00:00` (`_prover_worker.py:208-212`); `make_fixtures.py` rows are all `required` for PROVEN/LOCATED. `app/factory.py` and `docs/rehearsal/*.py` build no verdicts (`check_card.py` only validates). All 16 tracked verdict documents validate; the 17th is the deliberate `verdict.invalid.json`.

## 2. Fix for the HIGH

Pick one. (A) needs no regeneration and is what I would do tonight.

**(A) No code change: runbook guard.** In `pitch/DAY-PLAN.md` after line 22, run this right before the `--mark-stale` line and do not open `jidou-kit/` in Finder or run pytest in it between the two prover commands:

```bash
python3 -c "
import json,sys
from pathlib import Path
from app import prover as P
h=P.implementation_digest(P.implementation_files(Path(sys.argv[1]).resolve()))
old={i['evidence'].get('implementation_hash') for i in json.load(open(sys.argv[2]))['items']}
print('SUT unchanged since v1.1 proof' if old=={h} else 'SUT DIFFERS from v1.1 proof: mark-stale will flip every carried row')" jidou-kit /tmp/v11.json
```

Tested: prints `SUT unchanged since v1.1 proof` on `T/sut`, and `SUT DIFFERS …` after `touch T/sut/.DS_Store`. If it differs, `find jidou-kit -name .DS_Store -delete; rm -rf jidou-kit/.pytest_cache` and re-check; otherwise re-run the v1.1 proof first.

**(B) Code: `app/prover.py:260`.** Replace

```python
        if "__pycache__" in relative.parts:
```

with

```python
        if SUT_IGNORED & set(relative.parts):
```

and add above `implementation_files` (line 254):

```python
SUT_IGNORED = frozenset({"__pycache__", ".DS_Store", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git"})
```

These names are then neither hashed nor copied to the worker, so nothing executed goes unhashed. The toy SUT has none of them, so its implementation hash is unchanged, but `app/prover.py` is in `engine_hash`: every pinned verdict and web fixture must be regenerated again exactly as the fix agent did (FIXES-codex.md §5). README edits would still flip rows; that is "every SUT file" working as documented, so cover it with guard (A) either way.

Not fixed by either: the MEDIUMs. For the timestamp, validate `args.generated_at` against `contracts.TIMESTAMP_RE` right after `parser.parse_args` (`app/prover.py:555`). For `children`, raise in `required_documents` when `household.get("children")` is not a list (`oracle/jidouteate.py:258`). Both also change `engine_hash`.

## 3. Revise-beat dry run

```bash
T=$(mktemp -d /tmp/tekigo-rev.XXXXXX); cp -R examples/toy-sut $T/sut; head -c 32 /dev/urandom > $T/key
./run.sh prove --spec v1.1 --sut $T/sut --reuse-key-file $T/key --out $T/v11.json          # rc=1, 11.5 s
./run.sh prove --spec v2.0 --sut $T/sut --previous $T/v11.json --since v1.1 --mark-stale \
  --reuse-key-file $T/key --out $T/stale.json                                              # rc=1, 0.29 s
./run.sh prove --spec v2.0 --sut $T/sut --previous $T/v11.json --since v1.1 \
  --reuse-key-file $T/key --out $T/v20.json                                                # 237 rows carried
```

| by_state | v1.1 proof | after `--mark-stale` (v2.0) | re-proved v2.0 |
|---|---|---|---|
| PROVEN | 3 | 0 | 4 |
| LOCATED | 0 | 0 | 0 |
| OPTIONAL_DECLARED | 3 | 2 | 3 |
| OPTIONAL_ABSENT | 141 | 134 | 152 |
| MISSING | 193 | 158 | 194 |
| FORBIDDEN_PRESENT | 2 | 1 | 1 |
| STALE | 0 | 105 | 0 |
| UNVERIFIED | 0 | 0 | 0 |
| total | 342 | 400 | 354 |

STALE reasons after `--mark-stale`: `text changed` 48, `removed from target spec` 39, `class changed` 10, `law_params changed` 4, four combined reasons 1 each. No `implementation changed` / `engine changed`. This matches the coordinator's 400 rows / 105 STALE. Exit code 1 is `conformant: false`, expected for the toy.

## 4. Evidence for the HIGH and the clean probes

Each line is the mark-stale command above with a different `--sut` or one perturbation applied to `T/sut` after the v1.1 proof, then undone (`impl/engine` = rows whose reason is `implementation changed` / `engine changed`):

```text
baseline: STALE=105 PROVEN=0 OD=2 FP=1 UNV=0 total=400 impl/engine-reasons=0/0 other={}
relative-sut: STALE=105 …            (cd $T; --sut sut)
cwd-root: STALE=105 …                (cd /)
symlinked-sut: STALE=105 …           (ln -s $T/sut $T/link)
trailing-slash: STALE=105 …
other-HOME: STALE=105 …              (HOME=$(mktemp -d))
tz-epoch: STALE=105 …                (TZ=Asia/Tokyo SOURCE_DATE_EPOCH=1796000000)
touched-mtime: STALE=105 …           (touch $T/sut/*)
pycache: STALE=105 …                 (__pycache__/intake.cpython-315.pyc)
py39: STALE=105 …                    (Python 3.9.6 marking the 3.15.2 verdict)
explicit-general: STALE=105 …        households-24: STALE=105 …        seed: STALE=105 …
empty-dir: STALE=105 …               (mkdir $T/sut/emptydir)
households-25: STALE=342 PROVEN=0 OD=0 FP=0 UNV=0 total=400 other={'household count changed': 237}
DS_Store: STALE=342 PROVEN=0 OD=0 FP=0 UNV=0 total=400 impl/engine-reasons=237/0      (touch $T/sut/.DS_Store)
README-edit: STALE=342 PROVEN=0 OD=0 FP=0 UNV=0 total=400 impl/engine-reasons=237/0   (echo note >> README.md)
dot-git: STALE=342 … impl/engine-reasons=237/0                                         (.git/HEAD)
pytest_cache: STALE=342 … impl/engine-reasons=237/0                                    (.pytest_cache/v)
restored: STALE=105 PROVEN=0 OD=2 FP=1 UNV=0 total=400 impl/engine-reasons=0/0
changed-intake: STALE=342 PROVEN=0 … impl/engine-reasons=237/0                         (echo "# changed" >> intake.py)
identical-copy-other-dir: STALE=105 …
nonexistent rc=2 prove: SUT must be an existing readable directory
file-as-sut rc=2 prove: SUT must be an existing readable directory
empty-dir-sut: STALE=342 … impl/engine-reasons=237/0
symlink-outside rc=2 prove: symlink outside SUT: h
no-key changed sut {'MISSING': 25, 'OPTIONAL_ABSENT': 33, 'PROVEN': 0, 'STALE': 105, 'UNVERIFIED': 237, …}
same-spec sut  {'FORBIDDEN_PRESENT': 1, 'MISSING': 193, 'OPTIONAL_ABSENT': 141, 'OPTIONAL_DECLARED': 3, 'PROVEN': 3, 'STALE': 1, …}
same-spec sut2 {'PROVEN': 0, 'STALE': 342, everything else 0}
law2 same-spec Counter({'law inputs changed': 7, 'removed from target spec': 1}) PROVEN 0
```

`--households` must match the v1.1 proof (both default to 24); a different value marks all 237 carried rows `household count changed`. That is a real input change, not a false STALE, but it is an on-stage typo risk.

FIX-8 battery (new oracle vs b75940f oracle; `base` = the fixture's expected result):

```text
differential valid inputs: 9020 differences: 0 kakuninsho-required count: 219        (same line on 3.9.6)
I16 children key deleted               base=hold/['kakuninsho'] new={'status': 'accept', 'missing': []} old=accept
I16 supported deleted (default false)  base=hold/['kakuninsho'] new=accept old=accept          (documented default)
I16 supported=0                        new=ValueError: household.children.supported must be a bool   old=accept
I12 jan1 {} (year missing)             base=hold/['income_certificate'] new=accept old=accept
I12 jan1 year key " 2024"              base=hold/['income_certificate'] new=accept old=accept
I12 jan1 2024=None / 2024=0            new=ValueError: …jan1_resident_here.2024 must be a bool
I02 claimant={} / claimant missing     new=ValueError (employee must be a bool / claimant must be a dict)   old=accept
I02 employee=1                         new=ValueError: household.claimant.employee must be a bool
I16 children=dict / children=None      new=TypeError
I03 submitted tuple / set              new=ValueError: application.submitted must be a list of strings      old=accept
I03 household missing / household=[]   new=KeyError / AttributeError
```

FIX-8 mutants:

```text
I03 dict  oracle ValueError application.submitted must be a list of strings
I03 dict  submitted_dict_keys {'status': 'accept', 'missing': []}
I12 str   oracle ValueError household.claimant.jan1_resident_here.2024 must be a bool
I12 str   truthy_residence_string {'status': 'accept', 'missing': []}
mutants differ from oracle on valid INTAKE_CASES: {'submitted_dict_keys': 0, 'truthy_residence_string': 0}
in prover MUTANTS registry: [] registry size 24
```

FIX-9 `generated_at`, old (b75940f) vs new validator, newly rejected forms only:

```text
3.15.2: '2026-12-05T10:00:00+0900', '2026-12-05T10:00:00', '2026-12-05 10:00:00+09:00', '2026-12-05', '2026-12-05T10:00+09:00', datetime.now().isoformat()
3.9.6:  same list minus '+0900' (already rejected there)
still accepted on both: '1970-01-01T00:00:00+00:00', '…Z', '…+09:00', fractional seconds, datetime.now(timezone.utc).isoformat()
'2026-12-05T24:00:00Z': 3.15.2 old=ok new=ok · 3.9.6 old=REJ new=REJ
```

Not reproduced / not run: engine-change detection on the real repo (read-only rule; covered only by the fix's own test `test_mark_stale_detects_changed_engine`), Python 3.14, the wall time lost by the late `--generated-at` rejection on the Day build (toy proof is 11.5 s).
