# Toy intake checker

A hand-written adapter demo using synthetic TK-2 table cases. Law functions delegate to the reference oracle;
this does not demonstrate an independent implementation. The prover replaces each cited function with mutant
behavior before loading and executing the toy's own tests.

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
