<!-- Cross-family review (Integration Engineer, codex gpt-6.1-sol on ChatGPT Plus), reviewed main @ 8a29158; lane sandbox could not commit, copied verbatim by the board -->
# TK-5 / TK-6 independent review

Reviewed SHA: `8a29158455d1d087b91f5409c60cde8eb2a2ab6e`.
Branch: `NVM-314-tekig-review-tk-5-result-card-tk-6-factory-driver-cross-family`.
Scope: `app/web/`, `app/factory.py`, `factory/`, and their tests. Only this report was changed; no implementation fixes or new dependencies. No repository `AGENTS.md` exists at this SHA; the supplied agent instructions and `specs/LANES.md` TK-5/TK-6 govern this review.

| Reproduced | Severity | Location | Exact failing input | Finding and effect |
|---|---|---|---|---|
| **true** | MEDIUM | `app/web/serve.py:32`, `app/web/serve.py:44`, `app/web/serve.py:50` | `web/fixtures/escape.json` is a symlink to `outside.json` outside `web/`; initially that target contains `verdict-contract.json`. After preflight, set its contents to `OUTSIDE_SECRET`; request `GET /fixtures/escape.json`. | Preflight accepts the symlink and GET returns HTTP 200 with `OUTSIDE_SECRET`. URL spelling is checked, but the resolved file is not contained within the web root. Requires a local filesystem change or supplied symlink; the default listener is loopback. |
| **true** | MEDIUM | `app/web/index.html:272` | Load picker index 2 (`conformant`), set mock-slice fetch delay to 250 ms and status to 500, then click picker index 1 (`mock-slice`); inspect after 40 ms. | The selected button says `mock-slice`, while the card still says `Conformant`, `6 / 6`, and `designated city`. A stalled fetch preserves that previous result indefinitely. Error completion eventually clears it correctly. |
| **true** | MEDIUM | `app/factory.py:607`, `app/factory.py:651`, `app/factory.py:653` | `sut -> outside/`, where `outside/` is empty; one record `027-1.1` with `mapping: {schema_version: 1}` and `files/proof.txt` containing `RECORDED`; invoke replay with `--out sut`. | The freshness gate accepts an output symlink. Replay writes `proof.txt`, `mapping.json`, and `replay.json` into `outside/`. This needs the caller's destination to be a symlink; an ordinary recording alone did not escape a normal fresh destination. |
| **true** | LOW | `app/web/make_fixtures.py:166`, `app/web/make_fixtures.py:188`, `app/tests/test_web.py:57` | Remove `BUILDERS['verdict-injection.json']`, leaving committed fixtures intact; call `main(['--check'])` and run `app.tests.test_web.Fixtures`. | `--check` returns 0 and all 10 fixture tests pass despite the generator no longer producing the injection fixture. Comparison only covers names still emitted by the generator. This is a filename-set pinning gap; content changes are detected. |

Verdict: **CHANGES**. No CRITICAL or HIGH finding reproduced.

## Top 3 to fix first

1. **Contain served files** (`app/web/serve.py:44`): reject symlinks, including symlinked ancestor directories and `index.html`, or resolve the selected file and require containment within the intended root before opening it. Check at request time as well as preflight. Add an outside-target regression case.
2. **Clear the card when a pick starts** (`app/web/index.html:274`): remove the previous verdict, counts, rows and filters immediately, then show a loading state until the active request completes. Keep the sequence guard. Verify the intermediate pending state and an indefinitely pending fetch, as well as eventual errors.
3. **Reject output symlinks before replay writes** (`app/factory.py:607`): explicitly reject a symlink destination and define containment for destination ancestors; validate destination paths before opening them. Test an output symlink to an empty external directory. The current freshness check prevents the ordinary prepopulated nested-symlink case, but accepts this root-symlink case.

The remaining LOW fix is to compare the complete expected generated fixture filename set, excluding independently published `verdict-latest.json`, before comparing bytes.

## Reproduction commands

Run from this worktree root with `TMPDIR=/private/tmp PYTHONDONTWRITEBYTECODE=1`. The filesystem probes below create and remove their inputs in a temporary directory; they do not alter repository fixtures.

### Server and replay filesystem probes

```python
import json, tempfile, threading, urllib.request
from pathlib import Path
from app.web import serve
from app import factory

with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    web = t / 'web'
    (web / 'fixtures').mkdir(parents=True)
    (web / 'index.html').write_text('card')
    target = t / 'outside.json'
    target.write_text(Path('app/web/fixtures/verdict-contract.json').read_text())
    (web / 'fixtures' / 'escape.json').symlink_to(target)
    assert serve.check(web / 'fixtures') == [('escape.json', None)]
    server = serve.make_server(port=0, web=web)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        target.write_text('OUTSIDE_SECRET')
        url = 'http://127.0.0.1:%s/fixtures/escape.json' % server.server_address[1]
        with urllib.request.urlopen(url) as response:
            assert response.status == 200
            assert response.read() == b'OUTSIDE_SECRET'
    finally:
        server.shutdown()
        server.server_close()

    layer = t / 'recorded'
    files = layer / '027-1.1' / 'files'
    files.mkdir(parents=True)
    (files.parent / 'record.json').write_text(json.dumps({
        'kind': 'tekigo.factory.record', 'record_version': 1,
        'key': '027-1.1', 'mapping': {'schema_version': 1}}))
    (files / 'proof.txt').write_text('RECORDED')
    outside = t / 'outside'
    outside.mkdir()
    out = t / 'sut'
    out.symlink_to(outside, target_is_directory=True)
    factory.replay([layer], out)
    assert (outside / 'proof.txt').read_text() == 'RECORDED'
    assert sorted(p.name for p in outside.iterdir()) == [
        'mapping.json', 'proof.txt', 'replay.json']
```

### Pending failed load

```sh
node app/tests/web_harness.js app/web/index.html app/web/fixtures \
  --click 2 --delay fixtures/verdict-mock-slice.json:250 \
  --fail fixtures/verdict-mock-slice.json --click-nowait 1 \
  --wait 40 --wait 300
```

The snapshot after 40 ms has `mock-slice` pressed and the previous `Conformant` / `6 / 6` card; the final snapshot has an empty ratio and HTTP 500 error. This uses the page's actual script through its existing fake DOM harness; no full browser run was performed.

### Removed fixture generator entry

```python
import unittest
from app.web import make_fixtures
from app.tests import test_web
make_fixtures.BUILDERS.pop('verdict-injection.json')
assert make_fixtures.main(['--check']) == 0
suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_web.Fixtures)
result = unittest.TextTestRunner().run(suite)
assert result.testsRun == 10 and result.wasSuccessful()
```

## Verification and limits

- Baseline: `TMPDIR=/private/tmp PYTHONDONTWRITEBYTECODE=1 HOME=$(mktemp -d /private/tmp/nvm314-home.XXXXXX) python3 -m unittest`: **162 run, 161 passed, 1 skipped**, no failures. The skip is the expected unavailable `openpyxl` re-extraction test under empty HOME. App tests install their existing no-network socket guard. The launcher emitted an xcrun cache warning; unittest completed successfully. An earlier command whose HOME creation failed was superseded by this successful empty-HOME run.
- DOM strings: existing injection rendering checks pass. An additional temporary fixture with ID `<svg onload=alert(1)>` and state/method `"><img src=x onerror=alert(1)>` produced text only; row tags remained `tr`, `td`, `button`, `span`, `br`, and method classes rejected the payload. Gloss, stale reason, citations, test names and class values are escaped in the existing injection fixture. No unescaped DOM injection reproduced, including inputs bypassing the server's stricter contract gate.
- Load ordering: the existing slow-earlier-response race and completed-load-error tests pass. Finding 2 concerns the interval before the current request completes.
- Server traversal probes returned 404 for `/../outside.json`, `/%2e%2e/outside.json`, `/fixtures/%2e%2e/outside.json`, `/fixtures/..%2foutside.json`, and `/app/factory.py`. Finding 1 uses an allowed URL backed by an outside symlink target.
- Scope: 12 additional outputs (v1.1 plan, v2.0 plan, revise, each for all four municipality types) excluded every audit ID, `0270063`, and all three dead rows. The temporary slice deliberately promoted the dead rows to `role: build` and updated its counts; they remained excluded. No forbidden/audit/dead work item reproduced.
- Determinism: Python **3.9.6** and **3.13.18**, each with `PYTHONHASHSEED=1,2,42`, emitted identical bytes for both plan and revise. SHA256 of rendered plan: `bb9c33fe8f5ed3d49dc7c48cb6fbe41bc36a1492a22f52aaa36c1b400e6fb2fd`; revise: `03ce915fceab502bf80637d66fb32a0d727980c42a76ec312aaae30d76f20d6d`.
- Content drift: baseline plan/revise/fixture `--check` all returned 0. In-memory generator mutation `factory.CITATION_RULE += ' REVIEW_DRIFT'` made both factory checks return **1** against the untouched pinned outputs. `make_fixtures.GENERATED_AT = '2026-12-01T00:00:00Z'` made fixture check return **1**, reporting four changed fixtures. Finding 4 is specifically removal from the generated filename set.
- Replay uses relative paths obtained by walking actual recording files, rather than trusting a JSON filename list. Literal `..` and absolute mapping references do not become destination paths. Existing recorded-symlink rejection tests pass. No recording-only traversal into a normal fresh destination was found; races with concurrent filesystem writers were not stress-tested.

Delivery: **uncommitted — `REVIEW.md` only**. This run's filesystem policy permits reading `.git` but does not permit writing its metadata.
