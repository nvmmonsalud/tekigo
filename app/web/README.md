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

## Fixtures (all `method: "mock"`, IDs in the unused 02709xx range)

| File | What it shows |
|---|---|
| `verdict-contract.json` | TK-1's `app/tests/data/verdict.valid.json`, byte for byte: all 8 states once |
| `verdict-mock-slice.json` | 40 rows shaped like the intake slice, 3 `STALE` with law-param reasons |
| `verdict-conformant.json` | every ID conformant (designated city) |
| `verdict-empty.json` | no items, so not conformant: an empty verdict is not a pass |
| `verdict-injection.json` | `<img onerror>`, `<script>`, `"><svg onload>`, `</td></tr>` in every shown field; must render as text |

TK-4 writes real verdicts as `fixtures/verdict-latest.json` (validated, atomic replace). The card doesn't care
where a valid Verdict came from.

## Tests

`app/tests/test_web.py` covers the fixtures, the server, the page checked statically (stdlib) and the page
rendered. The rendered tests run the page's own `<script>` in Node against a fake DOM (`app/tests/web_harness.js`)
and parse the HTML it builds with `html.parser`. They are skipped when `node` is not on PATH. The live-server test
uses a child process as the HTTP client, because `app/tests/__init__.py` blocks sockets in the test process.
