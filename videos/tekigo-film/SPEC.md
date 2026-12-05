# Tekigō — 90 s explainer for judges

GOAL:    A judge who has never seen the repo can say, after 90 s: "Japan numbers every required function;
         Tekigō builds to those numbers, proves each one, and when the spec changes it re-works only
         what changed — even when the wording didn't."
OUTPUT:  HyperFrames, 1920 x 1080, 30 fps
TIME:    90 s x 30 = 2700 frames. Score 105 BPM: beat 0.571 s (17.1 f), bar 2.284 s (68.5 f), bar 0 at 0.065 s.
         Scene cuts sit on bar lines.
STORY:   Follow one ID. 機能ID 0270201 (child allowance amount by age band and birth order) travels:
         spec row → agent code citing it → PROVEN on the card → v2.0: same words, new law → STALE →
         work re-issued only for changed IDs → PROVEN again → the business-flow dashboard → close.
NUMBERS: Every figure is a CLAIMS.md row (34,366 / 10,013; 383 → 406, +65 / −42; Day v1.1: 41-ID slice,
         6 work items, 23 PROVEN, K = 6, 31/31 mutants; Day v2.0: 31 IDs re-issued, 23 no work, 27 PROVEN,
         0 STALE / 0 MISSING / 0 FORBIDDEN, 14:31 → 14:50; Oct 2024 third child 30,000 yen).
         Workflow figures come from docs/workflow-dashboard.md (fault drill: 3/7 observed, 2 required missed).
         Never: "certified", "live" over a recorded card, "re-proved only the changed IDs", "6 removals".

LOOK:    The product's own world: the result card.
         ground #F4F4F4 with a spreadsheet grid (96 x 48 px cells, 2 px #E2E5E9 lines) — the 機能要件 workbook;
         paper #FFFFFF; ink #111418; muted #5E6873; accent blue #1F5BD6 (the card's PROVEN chip) on the
         one focus per frame; red #B3261E only for missed / missing; STALE is the card's dashed black chip.
         Display Inter 900, -3% tracking, 120–260 px; Japanese Noto Sans JP 900; IDs and code IBM Plex Mono 600.
         Real screens are the card and the workflow view captured at 2x from the repo (Day verdicts, docs/evidence).
OBJECTS: the spec row (ID cell, requirement text, ◎/〇 mark); the selection box (4 px blue, Excel-style) that
         carries the eye from scene to scene; the card row for 0270201; the PROVEN chip; the dashed STALE chip;
         the 5-step rail Spec · Plan · Build · Prove · Revise (the card's own How-it-works strip).
MOTION:  enter expo.out 0.5 s; move power3.inOut 0.6 s; stamp = scale 1.5 → 1 with back.out(2) 0.35 s;
         typing 0.035 s / char; staggers 0.06 s. One hero move per shot; text never moves while being read.
SHOTS:   s01 0.00–6.92   34,366 rolls up → 10,013 in red "missed the deadline"
         s02 6.92–13.77  real spec rows type in, selection box lands on 0270201, ID blows up; "Every function has a number"
         s03 13.77–20.62 the national tool's own sentence: functional conformance out of scope → checked by hand
         s04 20.62–25.19 selection box floods blue → Tekigō 適合 "Build to the numbers. Prove every one."
         s05 25.19–32.04 rail: Spec. official workbook → 383 IDs
         s06 32.04–38.90 rail: Plan/Build. 6 work items → code typed with # 機能ID: 0270201
         s07 38.90–48.03 rail: Prove. real card row; callouts tests / law model / planted bugs; PROVEN stamp; 23 · 31/31
         s08 48.03–52.60 v2.0 lands: 383 → 406, +65 / −42
         s09 52.60–61.74 same sentence twice "text diff: no change"; law: 3rd child 30,000 yen; real STALE row
         s10 61.74–70.88 rail: Revise. 54 cells, 31 light; 14:31 → 14:50; real filter bar 27 / 0 / 0 / 0
         s11 70.88–80.02 workflow dashboard: fault drill, 2 required steps missed, named
         s12 80.02–90.00 "Evidence for the people who certify. Not a certificate." → mark + repo
BANNED:  dark void ground; glow, particles, gradients; cream paper + serif; three cards in a row; everything
         fading up; titles drifting after landing; docked logo; any number not in CLAIMS.md.
QA:      2.0 (34,366 legible), 5.5 (10,013 red), 11 (0270201 huge), 17 (quote), 23 (mark), 29 (383),
         36 (code with ID), 45 (row + callouts + PROVEN), 50 (406), 58 (STALE row), 67 (filter bar), 76 (missed steps), 88 (end card).
SOUND:   Placeholder bed: the KURA score (105 BPM) until a Tekigō score is generated. Fade out 87–90 s.
