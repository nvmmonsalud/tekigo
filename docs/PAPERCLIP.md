# Paperclip: the factory floor

Company **NVM Labs** (`NVM-*`). Project **Tekigō (適合)** `1fa67c30-3aa0-4417-bdca-608e9c9d3b09`, with workspace
`tekigo` (git_repo, this directory, `main`). Lanes get `.paperclip/worktrees/<issue>` (gitignored).
All issues were created **backlog + unassigned** (parked) on 2026-11-28; edges verified in `issue_relations`.

| Lane | Issue | Planned agent (family) | Blocked by | Wave |
|---|---|---|---|---|
| TK-1 contracts + selftest | NVM-298 | Head of Engineering (claude) | — | 1 |
| TK-2 law params + oracle + mutants | NVM-299 | Simulation Engineer (claude) | — | 1 |
| TK-3 PDF audit of the 6 claimed unlogged removals (result: 3 real) | NVM-300 | QA & Beta Coordinator (codex) | — | 1 |
| TK-4 prover engine | NVM-301 | Integration Engineer (codex) | NVM-298, NVM-299 | 2 |
| TK-5 result card | NVM-302 | Full-stack Engineer (claude) | NVM-298 | 2 |
| TK-6 factory driver + replay | NVM-303 | Head of Engineering (claude) | NVM-298 | 2 |
| TK-7 dress rehearsal (児童扶養手当) | NVM-304 | QA & Beta Coordinator (codex) | NVM-301, 302, 303 | 3 |
| TK-8 review: prover + oracle | NVM-305 | Full-stack Engineer (claude, cross-family to TK-4) | NVM-299, NVM-301 | 3 |
| TK-9 pitch pack + fallback video | NVM-306 | CEO (claude) | NVM-304 | 4 |
| TK-10 GBrain evidence brain (stretch) | NVM-307 | parked | NVM-304 | — |

**Dispatch rule (board):** assign wave by wave. Assignment is the wake; edges gate assigned dependants until their
blockers are `done`. Keep ≤ 3 Claude lanes concurrent (Max 5-hour window). The board merges each lane's exact
reviewed sha, re-runs `python3 -m unittest tools/test_tools.py` plus the lane's suite on `main`, and pushes.

**On Dec 5 the same board runs the product build:** `app/factory.py plan` emits one issue per 中項目 of the
児童手当 slice; the board posts them into this project and the builder lanes build `jidou-kit/` with 機能ID citations.
That board history is the "How" the judges score.
