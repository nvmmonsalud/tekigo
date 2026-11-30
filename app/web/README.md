# `app/web/`: result card (TK-5)

```bash
./run.sh serve                      # validates every fixture, then http://127.0.0.1:8766/
./run.sh serve --check              # validate only
python3 -m app.web.make_fixtures    # rebuild the mock fixtures (--check: exit 1 if a committed one differs or has no builder)
```

One static page (`index.html`, no build, no network, no external fonts) that reads only `fixtures/*.json` Verdicts
(`app/contracts.py`, schema v1). One row per 機能ID: state chip, class for the verdict's municipality type, the EN
gloss (labelled model-written), evidence counts (cites, tests, mutants killed/total, oracle cases), stale reason.
Click an ID for its citations and tests. A summary bar shows the conformant count, and the filters cover All,
Not conformant and each of the 8 states. The method chip shows `recorded | mock | live`.

**TK-5c additions**

- **Verdict | How it works** toggle (header). The verdict view is always the default. How it works is a 5-step
  strip, **Spec → Plan → Build → Prove → Revise**. Spec, Plan and Revise come from `fixtures/pipeline.json`. Build
  and Prove are computed from the selected verdict: IDs with citations/tests, `summary.by_state`, the conformant flag,
  and the 5 checks' totals (mutants killed/total and oracle cases, summed over items). The Prove and Revise buttons
  open the verdict view filtered to the not-conformant rows or to the `factory revise` affected IDs (the extra
  `Revise v1.1→v2.0` filter, shown only when the verdict has any of those IDs).
- **Scope: Demo slice (71) | All IDs**. Shown only for a verdict with IDs both inside and outside
  `data/spec/slice.json`, and then it defaults to the slice. It changes which rows and filter counts you see, and
  a note says it is a filtered view, not the verdict. The headline, ratio, bar and conformant flag always describe the
  full verdict.
- **EN gloss**: a verdict's own `gloss_en` wins (the prover writes null). Otherwise the 71 slice IDs take their
  hand-written gloss from `fixtures/gloss_en.json`, labelled `model-written gloss` in the cell. Other rows keep `—`.
- **Timestamp**: an epoch `generated_at` (the prover's reproducible default) reads `generated: pinned for
  reproducibility`, followed by `recorded_from` and the first 12 hex characters of `recorded_sha256`. A real timestamp
  is shown unchanged.

## Rules (ported from Aftershock, pinned in `app/tests/test_web.py`)

- **Escaping:** text goes through `esc()` (`div.textContent = t; return div.innerHTML`). Class attributes go through
  `cls()`, which returns only known values (states, methods). Every `${…}` in the page is `esc(` or `cls(`.
- **`fetch(url, {cache: "no-store"})`**, re-fetched on every fixture switch. The server also sends `no-store`.
  A slow earlier load never overwrites a later pick.
- **The card is cleared the moment a fixture is picked** (a `loading …` line until it lands), so an earlier
  card never sits under a new label, even if the fetch hangs. On a load error it stays cleared and the error is
  written with `textContent`.
- **Picker buttons only for fixtures that load.** `fixtures/verdict-latest.json` (TK-4's published prover output)
  gets a button only once it exists. `?fixtures/<name>.json` opens one fixture directly. Any other query is
  refused without fetching.
- **The server** (`serve.py`) refuses to start if any fixture fails `validate_verdict` or is not a regular file
  (a symlink, or a symlinked `fixtures/`). Each request opens its file again without following any link. It serves only `/`,
  `/index.html` and `/fixtures/*.json`, on 127.0.0.1.

## Fixtures

Mock fixtures (`method: "mock"`, IDs in the unused 02709xx range):

| File | What it shows |
|---|---|
| `verdict-contract.json` | TK-1's `app/tests/data/verdict.valid.json`, byte for byte: all 8 states once |
| `verdict-mock-slice.json` | 40 rows shaped like the intake slice, 3 `STALE` with law-param reasons |
| `verdict-conformant.json` | every ID conformant (designated city) |
| `verdict-empty.json` | no items, so not conformant: an empty verdict is not a pass |
| `verdict-injection.json` | `<img onerror>`, `<script>`, `"><svg onload>`, `</td></tr>` in every shown field; must render as text |

Recorded fixtures (`method: "recorded"`, real IDs; provenance in `recorded_from` / `recorded_sha256`):

| File | Source |
|---|---|
| `verdict-recorded-toy.json` | `app/tests/golden/toy-verdict.json` (toy SUT on v2.0) |
| `verdict-recorded-f8-caught.json` | `docs/evidence/f8-toy-caught-verdict.json` |
| `verdict-recorded-rehearsal.json` | `docs/rehearsal/verdict.json` (児童扶養手当) |
| `verdict-recorded-toy-stale.json` | `docs/evidence/toy-v1.1-verdict.json` (the toy proved on v1.1, `seed=20241001`, public golden key), put through `prove --spec v2.0 --previous <that> --since v1.1 --mark-stale` (`app.prover.invalidate`, no SUT code runs). `0270201` is STALE, `law_params changed`. `recorded_via` names the step |

Data files (not Verdicts; `./run.sh serve` validates them with their own gates; the picker never lists them):

| File | What |
|---|---|
| `pipeline.json` | Built by `make_fixtures` from `data/spec/*.json`, `data/raw/SHA256SUMS`, `factory/plan.json` and `factory/revise_v1.1_v2.0.json`, cross-checked against each other (input sha256s are recorded). `--check` fails if it drifts |
| `gloss_en.json` | Hand-written English glosses for the 71 slice IDs (model-written, from `slice.json`'s Japanese text). `make_fixtures` validates it (exactly the slice IDs, plain text) but never writes it |

To regenerate the v1.1 toy source after a prover change, run `P.prove(v1.1, params, examples/toy-sut, seed=20241001,
reuse_key=b"tekigo golden test key, not a secret")` and write the output with `P.dumps`. `ToyV11Golden` in
`app/tests/test_web.py` pins it.

TK-4 writes real verdicts as `fixtures/verdict-latest.json` (validated, atomic replace). The card doesn't care
where a valid Verdict came from.

## Tests

`app/tests/test_web.py` covers the fixtures, the server, the page checked statically (stdlib) and the page
rendered. The rendered tests run the page's own `<script>` in Node against a fake DOM (`app/tests/web_harness.js`)
and parse the HTML it builds with `html.parser`. They are skipped when `node` is not on PATH. The live-server test
uses a child process as the HTTP client, because `app/tests/__init__.py` blocks sockets in the test process.
