# Fallback media: the result card (Dec 5)

**Nothing here is live.** Every card below is an earlier, committed prover output replayed on the card with the
method chip **`recorded`**. No prover, model or Paperclip lane ran while this was filmed. If you show any of it,
say "recorded" out loud; never say "live" over these frames.

Source sha: **`05a92761e5f7fe22208701c142f1c956ae610580`** (branch `NVM-306-tekig-tk-9-pitch-pack-fallback-video`,
on `main` @ `f8fca10`). The card files served (`app/web/index.html`, `app/web/fixtures/*.json`) are byte-identical
to that commit. Recorded 2026-11-30 with `./run.sh serve --port 58731` and Playwright **1.65.1** (chromium-1255,
headless) at a **1280×800** viewport.

## Files

| File | What it shows | Chip |
|---|---|---|
| `card-walkthrough.webm` | 1280×800 VP9, **26.2 s**, 2.3 MB (`ffprobe`). Page load lands on the default `contract` mock for under a second, then: **recorded-toy** (All) → PROVEN filter (4 rows: `0270201`, `0270203`, `0270217`, `0270410`) → FORBIDDEN_PRESENT filter (`0270063`) → **recorded-f8-caught** (PROVEN 0) → **recorded-rehearsal** (児童扶養手当, 10 IDs). | `mock` for <1 s, then `recorded` throughout |
| `card-recorded-toy.png` | The toy SUT verdict on v2.0, PROVEN filter: the 4 PROVEN IDs with their mutant and oracle counts. | `recorded` |
| `card-recorded-f8-caught.png` | The same toy re-proved against the corrected oracle (F8): PROVEN 0, every one of the 4 is MISSING. | `recorded` |
| `card-recorded-rehearsal.png` | TK-7 dress rehearsal on 児童扶養手当 v4.0, 10-ID intake slice: not conformant (0 PROVEN). | `recorded` |
| `record.mjs` | The Playwright script that made the above. | — |

## Where each card comes from

| Fixture (in `app/web/fixtures/`) | Source (committed live prover output) | CLAIMS.md row |
|---|---|---|
| `verdict-recorded-toy.json` | `app/tests/golden/toy-verdict.json` (TK-4b golden: `P.prove(..., seed=20241001, reuse_key=<public test key>)`) | "Prover caught a real legal bug" (after the fix: 4 PROVEN, 0 mismatches) |
| `verdict-recorded-f8-caught.json` | `docs/evidence/f8-toy-caught-verdict.json` | "Prover caught a real legal bug" (4 PROVEN → MISSING, 37 oracle mismatches) |
| `verdict-recorded-rehearsal.json` | `docs/rehearsal/verdict.json` | "Second-benefit dress rehearsal" |

`python3 -m app.web.make_fixtures` builds them: the source file with `method` changed from `live` to `recorded`,
plus `recorded_from` and `recorded_sha256` (of the source bytes). `--check` and `app/tests/test_web.py` fail if a
fixture drifts from its source or if a source is not a `live` Verdict.

## What these do and do not show

- The toy is **our** small example SUT, not the Dec 5 intake checker. Our agents wrote both the toy and the oracle;
  the F8 pair demonstrates the mechanism, it is not a third-party catch (CLAIMS caveat).
- `generated_at` reads `1970-01-01` because the prover's reproducible default timestamp is the Unix epoch
  (`app/README.md`); it is not a claim of when the run happened.
- The rehearsal card covers only those 10 IDs. Its 0 PROVEN is missing coverage (no 児童扶養手当 oracle exists),
  not a pass.
- No STALE row and no revision run appear here: the v1.1 → v2.0 re-proof is a Day result.

## How it was made (reproducible)

```bash
git checkout 05a92761e5f7fe22208701c142f1c956ae610580
python3 -m app.web.make_fixtures --check
./run.sh serve --port 58731 &
# Playwright in a throwaway dir OUTSIDE the repo (no global install; chromium-1255 already cached):
PW=$(mktemp -d /tmp/tk9-pw.XXXXXX); cp pitch/fallback/record.mjs "$PW"; cd "$PW" && npm init -y >/dev/null
PLAYWRIGHT_BROWSERS_PATH=$HOME/Library/Caches/ms-playwright PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install playwright@1.65.1
PLAYWRIGHT_BROWSERS_PATH=$HOME/Library/Caches/ms-playwright node record.mjs http://127.0.0.1:58731 <repo>/pitch/fallback
ffprobe -v error -show_entries format=duration,size -of default=nw=1 <repo>/pitch/fallback/card-walkthrough.webm
```

The video context only clicks and waits; it takes no screenshots, because a full-page capture resizes the
viewport mid-video. The PNGs come from a second, unrecorded context.
