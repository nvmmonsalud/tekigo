# Timeline

## Week before (Nov 28 → Dec 4): Paperclip lanes, `specs/LANES.md`

| Day | Wave | Lanes (agent) | Exit |
|---|---|---|---|
| Nov 28 | 0 (board) | Repo, data, extract and diff tools, pack, Paperclip project | ✅ committed |
| Nov 28–29 | 1 | TK-1 contracts (Head of Engineering) · TK-2 law + oracle (Simulation Engineer) · TK-3 PDF audit (QA) | selftest green; oracle kills all mutants; audit verdict |
| Nov 30 | 2 | TK-4 prover (Integration Engineer) · TK-5 card (Full-stack) · TK-6 factory driver (Head of Engineering) | toy-sut verdict pinned; card serves fixtures |
| Dec 1–2 | 3 | TK-8 review (Full-stack, cross-family) · board merges · TK-7 rehearsal on 児童扶養手当 (QA) | REVIEW.md; REHEARSAL.md with wall times |
| Dec 3 | 4 | TK-9 pitch pack + fallback video (CEO) | 90 s script with real rehearsal numbers |
| Dec 4 | board | Fresh-clone check, `pre-event` tag, secret scan, rehearse ×3, invite teammate | `git clone` → `./run.sh selftest` green |

Claude Max: ≤ 3 concurrent Claude lanes (5-hour window). Codex lanes run on Pro 100.

## Dec 5 (build 14:30 → 19:45 submit)

| Time | NVM (board) | Teammate | Cutoff / fallback |
|---|---|---|---|
| 12:00–14:30 | Venue Wi-Fi + Paperclip health; `./run.sh selftest` | Read the one-pager; own the voice-over | — |
| 14:30–15:00 | `factory plan --spec v1.1` → post the issues | Record the screen of the spec xlsx + Paperclip board | — |
| 15:00–17:00 | Builder lanes build the 児童手当 slice; board merges | Card QA on mock fixtures; write EN glosses review | **17:00**: no merged build → use the replay builder, chip `mock` |
| 17:00–17:45 | `prove --spec v1.1` → card green/red | Capture the card | — |
| 17:45–18:30 | `factory revise v1.1→v2.0` → lanes fix only affected IDs → `prove --since v1.1` | Capture the STALE flip + re-prove | **18:30**: no revision run → show the diff + STALE card only |
| 18:30–19:15 | Fill CLAIMS Day rows; README "built on Dec 5" | Edit the 90 s video | **19:15**: video not done → use `pitch/fallback/` + voice-over |
| 19:15–19:45 | Public repo flip (after the secret scan), submit | Submit video | Submit by 19:40, not 19:45 |
