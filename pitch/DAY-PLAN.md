# Dec 5 day plan (14:30 → 19:45 JST), team of 2

**Deliverable:** a 90 s video (`docs/DEMO-SCRIPT.md`) + the GitHub URL. Portal closes **19:45**; we submit by
**19:40**. Freeze at **19:00**: after that, no code, only video and submission.

- **A = driver** (board seat in Paperclip): runs commands, merges lanes, owns the repo and CLAIMS.
- **B = capture + voice:** owns the screen recordings, the edit and the voice-over, and checks every chip.

Times in this file are plan times, not claims. Every number that goes on screen comes from `CLAIMS.md`
(Day rows filled from the Day artifacts at 18:30–18:45).

## Day flow

`factory plan` (v1.1) → Paperclip lanes build the intake checker in `jidou-kit/` → `prove` →
`factory revise v1.1→v2.0` → `prove --mark-stale` (the STALE card) → lanes fix the affected IDs →
`prove --since v1.1` → card.

```bash
KEY=~/.tekigo/operator.key          # once: mkdir -p ~/.tekigo && head -c 32 /dev/urandom > $KEY (never inside jidou-kit/)
./run.sh factory plan --spec v1.1 --slice data/spec/slice.json --municipality general          # -> factory/plan.json
./run.sh prove --spec v1.1 --sut jidou-kit --reuse-key-file $KEY --out /tmp/v11.json
cp /tmp/v11.json app/web/fixtures/verdict-latest.json && ./run.sh serve --port 8766            # card: "latest"
./run.sh factory revise --from v1.1 --to v2.0                                                  # -> factory/revise_v1.1_v2.0.json
# Guard, 3 s: --mark-stale now re-fingerprints jidou-kit, so ANY edit since the v1.1 proof (even a README) flips every
# carried row to "implementation changed". Must print "unchanged"; if not, re-run the v1.1 proof first. Same --households.
python3 -c "import json,sys;from pathlib import Path;from app import prover as P;h=P.implementation_digest(P.implementation_files(Path('jidou-kit').resolve()));o={i['evidence'].get('implementation_hash') for i in json.load(open('/tmp/v11.json'))['items']}-{None};print('jidou-kit unchanged since v1.1 proof' if o=={h} else 'jidou-kit CHANGED since v1.1 proof: re-run the v1.1 proof before --mark-stale')"
./run.sh prove --spec v2.0 --sut jidou-kit --previous /tmp/v11.json --since v1.1 --mark-stale \
  --reuse-key-file $KEY --out app/web/fixtures/verdict-latest.json                             # STALE card, no tests run
./run.sh prove --spec v2.0 --sut jidou-kit --previous /tmp/v11.json --since v1.1 \
  --reuse-key-file $KEY --out app/web/fixtures/verdict-latest.json                             # after the fixes
```

**Card fixture gotcha (Dec 5):** `app/web/fixtures/verdict-latest.json` is runtime-only (gitignored). While it sits in
the folder, `app/tests/test_web.py` fails 11 tests (committed fixtures must be mock). Before every gate run:
`mv app/web/fixtures/verdict-latest.json /tmp/` → gate → move it back. Never commit it; live verdicts go to `docs/evidence/dec5-*`.

Prove-time gotchas, checked on the toy on 2026-11-30: `0270410` (the 確認書) **does not exist in v1.1** (it is added as ◎ in v2.0).
Under the whitelist rule (基本方針 §5.1.4, CLAIMS) a mapped ID outside the spec counts as FORBIDDEN_PRESENT, so the v1.1 build must not implement it; `0270063` is on every work item's must-NOT list.

## Before Dec 5 (board, by Dec 4)

- [x] `factory/recorded/` holds six recorded builder layers (2026-12-02, 41 IDs, one per v1.1 work item; labelled
      **mock/replay** — see `factory/recorded/README.md`). The 17:00 "replay builder" fallback now has something to replay;
      it is a synthetic stand-in, not a product build, so the chip is `mock`.
- [ ] `pre-event` tag on the last pre-event commit; fresh clone → `./run.sh selftest` green.
- [ ] `pitch/fallback/` opens on the stage laptop (VP9 webm plays; PNGs open offline).
- [ ] The デジタル庁 table screenshot (0:00 beat) is on disk, not a live web page.

## Minute by minute

| Time | A (driver) | B (capture + voice) | Cutoff → fallback |
|---|---|---|---|
| 14:30 | `git pull`; `HOME=$(mktemp -d) python3 -m unittest -q` green; `python3 -m app.web.make_fixtures --check` | Start screen recorder test (1280×800); open xlsx + Paperclip board | Suite red → stop; fix or revert to `main` before anything else |
| 14:35 | `factory plan --spec v1.1 …`; `plan --check` | Record the xlsx 機能ID column (0:30 beat background) | Plan fails → use the committed `factory/plan.json` (pinned by tests) |
| 14:45 | Post the plan's issues to Paperclip; assign builder lanes (Claude concurrency limit: `docs/PAPERCLIP.md`) | Record the board with the issues appearing | Posting fails → assign the work items by hand from `plan.json` |
| 15:00 | Lanes build; A answers lane questions, reviews each done comment | Card QA on fixtures (`./run.sh serve`); draft voice lines for 0:00–0:42 | — |
| 16:00 | First merge into `main`; `prove --spec v1.1` on what's merged | Record one lane's diff showing `# 機能ID:` on code + test | No merge by 16:15 → A builds the intake IDs (`0270203`, `0270204`) by hand in the next 45 min |
| 16:30 | Merge remaining lanes; re-`prove`; publish `verdict-latest.json` | Record the product beat (0:08–0:30) on the built checker | **17:00: no merged build → `./run.sh factory replay --from factory/recorded/ …` + prove. The card chip will read `live`, not `mock`: the prover hardcodes `method: live` (`app/prover.py:480`) because it really ran, on recorded files. So burn in the caption `build: replayed mock, not agent-built` on every frame of it, say "replayed mock build", cut the 0:30 "agent lanes built each function" line, and never report its PROVEN count as _N_. If `factory/recorded/` is empty: use the `recorded-toy` card, chip `recorded`, and cut the product beat** |
| 17:00 | `prove --spec v1.1` final → copy to `/tmp/v11.json`; screenshot the card | Record the card beat (PROVEN filter, `0270201` evidence row) | Prover infra error (UNVERIFIED) → re-run once; else show it as is, no retouching |
| 17:15 | `factory revise --from v1.1 --to v2.0`; `prove --mark-stale` → STALE card | Record `./run.sh diff v1.1 v2.0` + the STALE card (`0270201`, `0270284`) | — |
| 17:30 | Post the revise work items; lanes fix only those IDs (`0270284` → `not_adopted` with its reason) | Write the 0:58–1:24 voice lines | — |
| 18:15 | Merge fixes; `prove --spec v2.0 --since v1.1`; note wall time from 17:15 for `_M_` | Record the re-proved card | **18:30: no revision run → show the diff + the `--mark-stale` STALE card only; cut the 1:14 beat and use the F8 line** |
| 18:30 | Fill the CLAIMS Day row (`_N_`, `_P_`, `_M_`, cost) from the verdict + timing; README "Built on Dec 5" | Edit: assemble 0:00–1:30; chips visible | Any Day number not measured → its beat is cut, never estimated |
| 18:45 | Secret scan (`git grep -nE 'sk-|BEGIN .*KEY|PAPERCLIP_'`); make the repo public | Record the voice-over | Voice not done by 18:55 → captions only |
| **19:00** | **Freeze.** Last commit pushed; note the head sha | Export the video | Video not exported by 19:15 → `pitch/fallback/card-walkthrough.webm` + the 0:00 table + voice-over, chips stated as `recorded` |
| 19:15 | Open the repo URL in a private window: README renders, `pitch/` visible | Watch the export once end to end with the never-say list | A never-say slip → re-record that line only, or cut it |
| 19:30 | Fill the submission form; paste the URL | Upload the video | Upload slow → start it now, don't wait for the form |
| **19:40** | **Submitted.** Screenshot the confirmation | — | Portal down → email organizers with URL + video link at 19:40 |
| 19:45 | Deadline | — | — |

## Never say

- **"6 removals"**: the audited count is **3** unlogged removals plus the `0270311` log/body contradiction.
- **"Certified" or "guaranteed conformant"**: it's evidence for the people who certify; the prover says "not
  certification or an OS sandbox".
- **"Nobody else does this"**: say "no product found".
- **Any number not in `CLAIMS.md`**, including Day numbers that weren't measured. No "about", no "roughly".
- **"Live" over a recorded card**: check the chip. `recorded` = an earlier prover run; `mock` = fixture or replay.
- **"Approved" for a 完了 application**: 完了 means formal review passed and the application was handed to the
  児童手当 system (`docs/contracts/SHINSEI-ENVELOPE.md`, board ruling). Approval (認定) is a separate step.
- **"We built the 申請管理 hand-off" / citing `0270008`**: the envelope simulates it; `0270008` is outside the slice.
