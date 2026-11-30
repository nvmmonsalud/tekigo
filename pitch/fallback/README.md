# Fallback media: the result card (Dec 5)

**Nothing here is live.** Every card below is an earlier, committed prover output replayed on the card with the
method chip **`recorded`**. No prover, model or Paperclip lane ran while this was filmed. If you show any of it,
say "recorded" out loud; never say "live" over these frames.

Source sha: **`af7c411d1a287aabc9f4a97c47aca432a98ae8a8`** (TK-5c, branch
`NVM-320-tk-5c-how-it-works-view-on-the-result-card-demo-readiness-fixes`, on `main` @ `c7ec16e`). The card files
served (`app/web/index.html`, `app/web/fixtures/*.json`) are byte-identical to that commit. Re-recorded 2026-11-30
(first recording: TK-9 @ `05a9276`) with `./run.sh serve --port 58731` and Playwright **1.65.1** (chromium-1255,
headless) at a **1280×800** viewport.

Since TK-5c the recorded cards look different: the sticky header keeps the `recorded` chip on screen while scrolling;
the meta line reads `generated: pinned for reproducibility` plus `recorded_from` and a short sha in place of
`1970-01-01`; full-spec verdicts open on the **Demo slice (71)** view; and slice IDs carry an EN gloss labelled
`model-written gloss`. The headline (for example `159 / 354`, Not conformant) is always the full verdict.

## Files

| File | What it shows | Chip |
|---|---|---|
| `card-walkthrough.webm` | 1280×800 VP9, **44.2 s**, 4.7 MB (`ffprobe`: 4,705,834 bytes). Page load lands on the default `contract` mock for under a second, then: **recorded-toy** (demo slice) → PROVEN filter (4 rows: `0270201`, `0270203`, `0270217`, `0270410`) → FORBIDDEN_PRESENT filter (`0270063`) → **How it works** (Spec → Plan → Build → Prove → Revise, 7 s) → **recorded-f8-caught** (PROVEN 0) → **recorded-rehearsal** (児童扶養手当, 10 IDs) → **recorded-toy-stale**, Revise v1.1→v2.0 filter, scrolled to `0270201` STALE `law_params changed`. | `mock` for <1 s, then `recorded` throughout |
| `card-recorded-toy.png` | The toy SUT verdict on v2.0, demo-slice view, PROVEN filter: the 4 PROVEN IDs with their mutant and oracle counts. | `recorded` |
| `card-how-it-works.png` | The How-it-works view on `recorded-toy`: Spec 383 live → 406, +65 / −42; Plan 6 work items / 41 IDs, must-NOT `0270063`; Build/Prove from the toy verdict; Revise 31 affected IDs, `0270201` and `0270284`. | `recorded` |
| `card-recorded-toy-stale.png` | The toy proved on v1.1, then `--mark-stale` onto v2.0 (no tests run): Revise filter, `0270201` **STALE**, `law_params changed`, its old 11/11 mutants and 806 oracle cases still shown as the evidence that went stale. | `recorded` |
| `card-recorded-f8-caught.png` | The same toy re-proved against the corrected oracle (F8): PROVEN 0, every one of the 4 is MISSING. | `recorded` |
| `card-recorded-rehearsal.png` | TK-7 dress rehearsal on 児童扶養手当 v4.0, 10-ID intake slice: not conformant (0 PROVEN). | `recorded` |
| `record.mjs` | The Playwright script that made the above. | — |

## Where each card comes from

| Fixture (in `app/web/fixtures/`) | Source (committed live prover output) | CLAIMS.md row |
|---|---|---|
| `verdict-recorded-toy.json` | `app/tests/golden/toy-verdict.json` (TK-4b golden: `P.prove(..., seed=20241001, reuse_key=<public test key>)`) | "Prover caught a real legal bug" (after the fix: 4 PROVEN, 0 mismatches) |
| `verdict-recorded-f8-caught.json` | `docs/evidence/f8-toy-caught-verdict.json` | "Prover caught a real legal bug" (4 PROVEN → MISSING, 37 oracle mismatches) |
| `verdict-recorded-rehearsal.json` | `docs/rehearsal/verdict.json` | "Second-benefit dress rehearsal" |
| `verdict-recorded-toy-stale.json` | `docs/evidence/toy-v1.1-verdict.json` (the toy proved on **v1.1**, same seed and public key), put through `prove --spec v2.0 --previous <that> --since v1.1 --mark-stale` (`recorded_via`) | "児童手当 v2.0 has 406 IDs" / "v1.1 → v2.0 diff" (the revision story); no Day number |

`python3 -m app.web.make_fixtures` builds them: the source file with `method` changed from `live` to `recorded`,
plus `recorded_from` and `recorded_sha256` (of the source bytes). For the STALE card the `--mark-stale` step
(`app.prover.invalidate`) runs at build time. `--check` and `app/tests/test_web.py` fail if a fixture drifts from its
source or if a source is not a `live` Verdict. The How-it-works numbers come from `app/web/fixtures/pipeline.json`,
built by the same script from committed files.

## What these do and do not show

- The toy is **our** small example SUT, not the Dec 5 intake checker. Our agents wrote both the toy and the oracle;
  the F8 pair demonstrates the mechanism, it is not a third-party catch (CLAIMS caveat).
- `generated_at` is the Unix epoch because that is the prover's reproducible default timestamp (`app/README.md`).
  The card shows `generated: pinned for reproducibility` rather than a date. It is not a claim of when the run happened.
- The rehearsal card covers only those 10 IDs. Its 0 PROVEN is missing coverage (no 児童扶養手当 oracle exists),
  not a pass.
- The STALE card shows only the **mark-stale** half of the revision: v1.1 evidence invalidated by the v2.0 spec
  and law params, with no tests run. Nothing was re-proved or rebuilt. The re-proof (`0270201` PROVEN again,
  `0270284` OPTIONAL_ABSENT) and its timing are Day results.
- The demo-slice view is a filter. In the toy, 48 of 354 IDs are in the slice; the verdict is still the full 354.

## How it was made (reproducible)

```bash
git checkout af7c411d1a287aabc9f4a97c47aca432a98ae8a8
python3 -m app.web.make_fixtures --check
./run.sh serve --port 58731 &
# Playwright in a throwaway dir OUTSIDE the repo (no global install; chromium-1255 already cached):
PW=$(mktemp -d /tmp/tk5c-pw.XXXXXX); cp pitch/fallback/record.mjs "$PW"; cd "$PW" && npm init -y >/dev/null
PLAYWRIGHT_BROWSERS_PATH=$HOME/Library/Caches/ms-playwright PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install playwright@1.65.1
PLAYWRIGHT_BROWSERS_PATH=$HOME/Library/Caches/ms-playwright node record.mjs http://127.0.0.1:58731 <repo>/pitch/fallback
ffprobe -v error -show_entries format=duration,size -of default=nw=1 <repo>/pitch/fallback/card-walkthrough.webm
```

The video context only clicks and waits; it takes no screenshots, because a full-page capture resizes the
viewport mid-video. The PNGs come from a second, unrecorded context.
