# Toy intake checker

A small standalone implementation using synthetic structured inputs. `intake.py` implements age/fiscal-year
arithmetic, income/amount rules and document decisions itself. `law.json` is an exact snapshot of the cited
parameters in `params/jidouteate_law.json`; `cases.json` freezes TK-2's hand-derived tables as test data. No SUT
module or test imports executable oracle code. The prover compares it in a separate process and replaces cited
functions with metadata-preserving mutants before loading its tests.

This is an independent implementation of the existing model, not an independent legal review. In particular,
the oracle's `in_care` convention for supported older siblings is retained pending the separate F8 review.
The random probes can find applicable mutants its hand tables do not kill; such an ID is honestly `MISSING`.

Eight build IDs from `data/spec/slice.json` are mapped: `0270201`, `0270203`, `0270217`, `0270410`,
`0270205`, `0270206`, `0270207` (not adopted), `0270208`. The deliberately mapped `0270063` bank-export
handler is forbidden for `general`. The required notice `0270396` is deliberately absent.

The full spec is evaluated: other missing required IDs also fail. A toy demo never implies full-spec coverage.
`0270410` is absent from v1.1, so its existing implementation is forbidden against that older spec.

```sh
./run.sh prove --spec v2.0 --sut examples/toy-sut --out /tmp/toy.json
# exit 1: expected nonconformance
./run.sh prove --spec v2.0 --sut examples/toy-sut --since v1.1 --out /tmp/toy-revised.json
```

The full, validated baseline is pinned in `app/tests/golden/toy-verdict.json`. It includes deterministic
fingerprints of the prover implementation; regenerate it deliberately after changing that implementation.

Golden reproduction uses seed `20241001` and the public **test-only** key in `app/tests/test_prover.py`.
Normal proof runs draw a new seed; the seed is visible in the evidence for replay. See `app/README.md` for the
report boundary, import policy and operator-key requirements for saved evidence.


**Board, 2026-11-30 (TK-2b reconciliation):** `law.json` and `cases.json` were refreshed from `params/jidouteate_law.json` and `oracle/cases.py` after TK-2b confirmed F8. With the old copies the prover flagged this toy NOT conformant (4 PROVEN -> MISSING, 37 oracle mismatches; `docs/evidence/f8-toy-caught-verdict.json`). After mirroring the corrected sibling rule (`in_care` applies to 児童 only), all 4 are PROVEN again with 0 mismatches and every new mutant killed.
