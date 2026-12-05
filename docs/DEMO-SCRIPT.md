# 90-second video script (the submission)

Submission: this 90 s video plus the GitHub URL, due **Dec 5 19:45 JST** (submit by 19:40, `pitch/DAY-PLAN.md`).
Screen recording only, no AI sizzle. Story: **product → factory + proof → close.**

**Numbers rule.** Every number spoken or shown is a `CLAIMS.md` row, worded as there (the row is named in
brackets). `_N_`, `_M_`, `_P_` are Day numbers: read them off the Day card and the timing log on Dec 5, write them
into the CLAIMS Day row first, never estimate. A beat without its Day number is cut, not guessed.

**Chip rule.** The card's method chip is on screen in every card beat. Say "recorded" whenever it reads
`recorded`; never say "live" over a `recorded` or `mock` chip. Fallback media: `pitch/fallback/README.md`.

| t | Screen | Chip (fallback) | Voice (EN) |
|---|---|---|---|
| 0:00–0:08 | デジタル庁 table: 34,366 / 10,013 highlighted | — | "Japan moved 34,366 city systems onto one national spec. 10,013 missed the deadline." [Systems in scope / missed the FY2025 deadline] |
| 0:08–0:30 | **Product, ≤ 22 s.** The 児童手当 intake checker built on Dec 5 (`jidou-kit/`): a synthetic online application arrives the official way, from マイナポータル through the 共通機能 申請管理 hand-off (envelope `docs/contracts/SHINSEI-ENVELOPE.md`, TK-2c; the hand-off itself, `0290009` → `0270008`, is **simulated by the envelope, not built**: `0270008` is outside the slice, so never show or cite it as proven) → the checker lists the documents this household owes → one is missing → the application goes to 返戻・保留 with the missing type recorded (`0270203`) → the notice prints (`0270204` on the v1.1 build; v2.0 renumbers it to `0270396`) → the 申請管理 status goes to **要再申請** with the missing type as the city's comment (`0290008`) → approval stays blocked. | — (fallback: none, cut to 0:30 and lengthen the card beat; never show a mock as the product) | "This is a city's intake checker for child allowance. An online application comes in through the national intake function; it knows which documents this family owes, holds the application with the missing one named, prints the notice, and tells the applicant what to resend. Every one of those steps is a numbered function in the national spec." |
| 0:30–0:42 | Paperclip board: the issues `factory plan` posted (one per spec section, each listing its 機能IDs); an agent lane's diff with `# 機能ID: 0270203` on code and test | — | "We didn't write it by hand. A Paperclip factory turned the official spec into work items, and agent lanes built each function, citing its ID." |
| 0:42–0:58 | Result card on the Day build (v1.1): PROVEN filter, then the evidence row of `0270201` (mutants killed / total, oracle cases) | `live` (fallback: `recorded-toy`, `pitch/fallback/card-recorded-toy.png`; say "recorded") | "Then Tekigō proves each ID: the cited tests pass, and where the law sets a number, the code agrees with an independent model of the law and every bug we plant gets caught. 23 IDs proven, 6 of them against the law model." [Day row: v1.1 agent build: N = 23, K = 6, mutants 31/31]. Never say "every bug gets caught" over the whole 23: IDs with no law parameter carry 0 mutants and 0 oracle cases on the card |
| 0:58–1:14 | `./run.sh diff v1.1 v2.0`, with a burned-in caption, because the terminal prints the raw extraction (`from_count 386 … removed 45`): **`386 rows − 3 struck = 383 live → 406 · +65 · −45 raw − 3 struck = −42 live`** [CLAIMS rows 14–15] (or show the card's How-it-works diff line, which already carries `live 383, struck 3, removed_live 42`). Then the card from `prove --spec v2.0 --previous <v1.1 verdict> --mark-stale` (no tests run): `0270201` **STALE**, stale reason `law_params changed`; `0270284` STALE (`class changed; law_params changed`) | `live`: the prover ran, nothing was rebuilt (fallback: card `recorded-toy-stale`, `pitch/fallback/card-recorded-toy-stale.png`, say "recorded"; at 18:30 this beat is the whole revision story) | "Then the government revises the spec: 383 IDs become 406, +65, −42. Tekigō marks stale only what changed. This one kept its wording, but the law behind it changed: the third child now gets 30,000 yen, so its old proof no longer counts." [児童手当 v2.0 has 406 IDs; v1.1 → v2.0 diff; Oct 2024 amounts] |
| 1:14–1:24 | Card after the lanes worked only the `factory revise` IDs and `prove --spec v2.0 --since v1.1` (Day card `docs/evidence/dec5-jidou-kit-v2.0-wired-verdict.json`): `0270201` PROVEN again; `0270284` **OPTIONAL_DECLARED** (◎ → ○ in v2.0: the income limit was abolished; this build keeps it and it is re-proved against the new law, 3/3 mutants); 0 STALE / 0 MISSING / 0 FORBIDDEN in the slice | `live` (fallback: cut this beat and use the F8 line below; say nothing about a fix) | "Agents got work only for the 31 IDs that changed; then every ID was re-checked: 27 proven on the new spec, nothing stale, nothing missing, in about 20 minutes." [Day row: v1.1 → v2.0 re-certification]. Never say "re-proved only the changed IDs": 0 were carried forward |
| 1:24–1:30 | Close: the repo URL and one line: "Evidence for the people who certify. Not a certification." | — | "Tekigō: build to the national spec, prove every ID, re-prove on every revision. It's evidence, not a certificate." |

## Lines that may replace a beat (pre-event, all in CLAIMS)

Use one only when a Day beat is cut. Each fits in about 6 s.

- **The F8 catch** (fallback cards `recorded-toy` → `recorded-f8-caught`): "When we corrected our own legal model,
  the prover flagged our example system: 4 PROVEN IDs went MISSING on oracle mismatches. We fixed it: 4 PROVEN,
  0 mismatches. Our agents wrote both sides, so this shows the mechanism, not a third-party catch." [Prover caught
  a real legal bug]. The caveat sentence is not optional.
- **The spec itself:** "Checking the government's own PDFs, 3 active requirements vanish from v2.0 with no
  deletion entry." [Unlogged removals]. Say **3**. Never 6.
- **Second benefit:** "We rehearsed a second benefit, 児童扶養手当, on a recorded synthetic build: from downloading the official spec to a verified card in 340 seconds. It came out not
  conformant: there's no legal model for it yet, and the card says so." [Second-benefit dress rehearsal]

## Aftershock

None in the video. If a judge asks in Q&A: one line, "our other project measures what the next change will
cost; here, it would price adding 児童扶養手当". No number.

## Before recording the voice

- [x] Every Day number above is in a CLAIMS Day row (filled 2026-12-05 from `docs/evidence/dec5-*`).
- [ ] The chip in each captured card frame matches the "Chip" column; "live" is only said over a `live` chip.
- [ ] Nothing from the never-say list (`pitch/DAY-PLAN.md`).
