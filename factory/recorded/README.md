# Recorded builder outputs

**Not a product build. Mock/replay only.** The six records here are a synthetic builder stand-in written on
2026-12-02 to give the offline replay fallback something real to replay. No Paperclip lane, model call or live
application produced them; `record.json` says so in `builder` and `note`. Inputs are synthetic fixtures only
(`data/spec/slice.json`, `params/jidouteate_law.json`, `examples/toy-sut/cases.json`); there is no real PII.
When any of it is shown, say **`mock`** or **`recorded`** — never "live product".

Format: `factory/README.md` § Recording format. Six layers, one per `factory/plan.json` work item:

| Record | Work item | IDs |
|---|---|---|
| `027-1.1/` | 認定請求受付 | 20 (`0270195`–`0270210`, `0270365`, `0270368`–`0270370`) |
| `027-1.2/` | 認定審査 | 7 (`0270211`, `0270213`–`0270218`) |
| `027-2.3/` | 額改定要件審査 | 1 (`0270238`) |
| `027-5.2/` | 現況届受付 | 7 (`0270273`–`0270279`) |
| `027-5.3/` | 現況審査 | 5 (`0270280`–`0270284`) |
| `027-6.2/` | 支払額算定 | 1 (`0270304`) |

The files merge into a `jidou_kit/` package. `027-1.1` carries the shared `jidou_kit/core.py`, `law.json`
(an exact copy of `params/jidouteate_law.json`) and `tests/cases.json` (the committed TK-2 hand tables); the
later records add one module and one test file each, and import the package. The law-linked IDs use the same
independent implementation as `examples/toy-sut` (no oracle imports); the non-law IDs are small in-memory
synthetic operations.

## Verified on 2026-12-02 (clean destination)

```bash
python3 -m app.factory replay --from factory/recorded/ --out /tmp/sut --plan factory/plan.json
# replayed 6 recordings (17 files, 41 mapped IDs) into /tmp/sut (method: recorded)   [exit 0, 0 warnings]
python3 -m app.contracts Mapping /tmp/sut/mapping.json          # ok as Mapping
cd /tmp/sut && HOME=$(mktemp -d) python3 -m unittest discover -s tests -t . -q   # Ran 41 tests, OK
python3 -m app.prover --spec v1.1 --sut /tmp/sut --seed 5688669522866310455 \
  --generated-at "2026-12-02T12:30:00+09:00" --out docs/evidence/replay-fallback-v1.1-verdict.json
# exit 1 (nonconformant, as expected): 23 PROVEN, 18 OPTIONAL_DECLARED among the 41 planned IDs,
# 173 MISSING / 126 OPTIONAL_ABSENT outside the slice, FORBIDDEN_PRESENT 0, UNVERIFIED 0
```

The verdict is `docs/evidence/replay-fallback-v1.1-verdict.json` (`method: live` — the prover executed the
replayed files; the files themselves are recorded). The prover evaluates the whole v1.1 spec, so it is
`conformant: false`: this SUT is the 41-ID slice, not the full v1.1 spec (340 evaluated rows). The six
law-linked IDs passed with every applicable mutant killed (11/11, 7/7, 4/4, 3/3, 3/3, 3/3) and
806/2168/2168/806/806/806 oracle cases.

`factory/recorded/README.md` (this file) is ignored by replay; only directories with a `record.json` are
read. Do not add other directories under this layer — replay treats every non-dot directory as a record.
