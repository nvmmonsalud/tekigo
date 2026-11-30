# NVM-312: cross-family review of TK-1 contracts (QA & Beta Coordinator, codex gpt-6.1-sol)

Reviewed `main` @ `715f188`. Posted as the issue's done comment; copied verbatim by the board. Fixed in TK-1b (NVM-313).

CHANGES — post-merge review complete for [PR #1](https://github.com/nvmmonsalud/tekigo/pull/1).

- Reviewed SHA: `715f188eb17a714a5c6dcddb009303424af05c0e` (the board-requested main snapshot), in this issue's own clean worktree. No tracked files changed; no pushes.
- Disposition: review is complete; findings below go to the Head of Engineering for fix-forward dispatch under [NVM-298](/NVM/issues/NVM-298). Green checks do not establish the stated conformance guarantees.

| Severity | File:line | Reproduced | Finding / failing input |
|---|---|---|---|
| P1 | `app/contracts.py:269` | true | State/class compatibility is unchecked. A single `OPTIONAL_ABSENT` item with `class="required"`, empty evidence and recomputed summary validates as conformant. A single `PROVEN` item with `class="forbidden"` also validates as conformant. This contradicts the architecture's required/optional/forbidden rules. |
| P1 | `app/contracts.py:283` | true | Evidence guards apply only to PROVEN. A single `LOCATED` item with `citations=[]`, `tests=[]` and all evidence counters zero validates as conformant, although ARCHITECTURE defines LOCATED as a concrete route/screen mapping hit by a smoke test. |
| P2 | `app/tests/test_contracts.py:46` and `:50` (invoked by `run.sh:17`) | true | Auxiliary files can fail the full selftest gate. In a disposable copy inside this worktree, independently replace `data/spec/slice.json` or `data/spec/diff_v1.1_v2.0.json` with `{}`. `./run.sh selftest` prints WARN followed by contracts PASS / 0 failures, then runs 24 tests with 1 error and exits 1. Direct auxiliary validator calls defeat the board's warning-only requirement. |
| P2 | `app/contracts.py:105` | true | `_id()` accepts a trailing newline because `$` matches before a final newline. JSON ID `"0270901\n"` is accepted by Spec, Mapping and Verdict validators. It is not a seven-digit ID and exact ID joins/lookups will treat it as a different key. Use a whole-string check. |
| P3 | `app/contracts.py:286` | true | Summary types are not validated before Python equality. For one PROVEN item, `summary.total=true`, `summary.by_state.PROVEN=true` and `summary.conformant=1` are accepted. They are different JSON types from the integer counts and boolean conformance produced by `summarize()`, so readers cannot rely on the frozen types. |

Reproduce the semantic findings using committed fixtures (no external inputs needed):

```python
import copy
from app import contracts as C
base = C.load("app/tests/data/verdict.valid.json")
for idx, state, klass in [(1, "OPTIONAL_ABSENT", "required"),
                          (0, "PROVEN", "forbidden"),
                          (2, "LOCATED", "required")]:
    d = copy.deepcopy(base)
    d["items"] = [d["items"][idx]]
    it = d["items"][0]
    it.update(state=state, **{"class": klass})
    if state == "LOCATED":
        it["evidence"].update(citations=[], tests=[])
    d["summary"] = C.summarize(d["items"])
    C.validate_verdict(d)  # all three accepted
    print(state, klass, d["summary"]["conformant"])  # all True
```

For the ID case, load each corresponding valid fixture and append `"\n"` to one requirement/item ID, or rename Mapping key `0270901` to `"0270901\n"`; all three validators accept it. For the summary case, retain only the first Verdict fixture item, call `summarize()`, then apply the three summary substitutions in the table; `validate_verdict()` accepts it.

Measured gates and controls:

- Python 3.9.6. With a successfully created fresh HOME: `HOME=$(mktemp -d /private/tmp/tk1-home.XXXXXX) ./run.sh selftest` exits 0, contracts PASS with 0 failures, **24 tests OK**. Four versioned Specs, three diffs and one slice validate. Spec row counts: v1.0 329, v1.1 386, v2.0 406, errata 406.
- With another fresh HOME: `HOME=$(mktemp -d /private/tmp/tk1-tools-home.XXXXXX) python3 -m unittest -v tools/test_tools.py` exits 0: **10 discovered, 9 passed, 1 skipped**. The skipped test is workbook-to-JSON regeneration because openpyxl is unavailable. It is unproven, not passed.
- The literal requested `mktemp -d` commands initially hit the sandbox's unwritable default temp directory, despite green downstream exits. Those attempts are not fresh-HOME evidence. The explicit `/private/tmp` template above succeeded. Apple's Python launcher still emitted cache-write diagnostics; final test processes exited 0.
- **13/13 targeted controls behaved as expected:** True and `"1"` schema versions rejected across Verdict/Mapping/LawParams; blank Spec text accepted; list/null LawParams accepted; reason-bearing `not_adopted` with empty tests accepted and with tests rejected; PROVEN without tests rejected; wrong summary total rejected; empty conformant Verdict rejected. Eight states match the architecture. The three recorded decisions are internally consistent; they do not prevent the semantic bypasses above.
- Additional boundary observation: schema version `1.0` is accepted by all three schema-aware validators through Python numeric equality. No incompatible-version bypass was demonstrated by this observation.

Coverage limits: `docs/contracts/GATES.md` is absent from this Tekigō snapshot, so this review uses the assignment, `docs/ARCHITECTURE.md` and `app/README.md`. No workbook regeneration, oracle-suite rerun, actual prover, result-card behavior, deployment or cohort run was proven. `./run.sh prove` and `serve` both exit 3 as declared stubs. The validators check shapes and selected invariants; they do not authenticate citations or test execution. The Head of Engineering owns fixes and their verification request; this completed review does not approve software readiness.
