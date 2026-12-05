# Tekigō — "The Checkpoint", 90 s promo

GOAL:    A stranger can say after 90 s: "AI will build whole city systems. Tekigō is the checkpoint that shows,
         per 機能ID, whether the code meets Japan's national spec, with evidence. Today: child allowance."
OUTPUT:  HyperFrames, 1920 x 1080, 30 fps.
TIME:    90 s x 30 = 2700 frames. Grid 120 BPM: beat 0.5 s (15 f), bar 2 s (60 f). Every scene seam sits on a bar,
         so a music bed at 120 BPM drops in without retiming.

FACTS (all from the wiki, README, CLAIMS.md or the real dashboard):
         1,788 local governments · 34,366 core systems · one national spec · every required function has a 7-digit
         機能ID · 児童手当 383 → 406 IDs (+65 / −42) · national test tool: functional conformance out of scope
         (適合確認試験実施手順書) · 8 phases, AI in all of them = the vision · Tekigō = phase 5 Code Review, spec
         conformance only; Security is a separate review · system checked: jidou-kit, built by Paperclip AI agents ·
         import whole source on a screen (in development) · dashboard: 8 workflows, 94 activities, 85 %,
         80 / 4 / 2 / 8 · inspector: intake.check_application · 0270203 · 18 witness tests ·
         future (design, not built): CI, spec versions in Git, auto-update, whole factory AI, all 20 business areas.
WORDING: "evidence", never "guarantee" or "certify". Future items carry the tag "Design · not built yet".
         Import carries "In development".

LOOK:    The product's own world, pushed big.
         paper #F4F5F2, surface #FFFFFF, ink #17201E, muted #68726E.
         Brand: deep green #1D5546 → #3F9A6B (the mark's 135° gradient). Accent = brand green, one focus per frame.
         The four status colours are the film's only other colours, and only where they mean the status:
         covered #3F9A6B / fill #E3F2E9, partial #E0A53A, unverified #7FA3D3, no code #D9667D / ink #A0374D.
         Display Inter 900, -4 % tracking, 120–300 px. Japanese Noto Sans JP 900. IDs JetBrains Mono 700.
         Worlds: (1) paper with a wall of cells; (2) ink spec sheet (rows of real requirement text);
         (3) green flood; (4) a CSS-3D factory floor in mint #E7EEE9 with white stations; (5) the real product on paper;
         (6) the future as a blueprint: deep green #123F34 with 2 px #CFE3D8 linework and a 48 px grid at 12 %;
         (7) paper for the end card.
OBJECTS: a status cell (rounded 6 px, 1 px stroke, glyph ✓ ◐ ○ ×) — the carrier the eye follows across worlds;
         a 機能ID plate (mono digits in a white tile); a spec row; a factory station (white box, phase number,
         label, conveyor); a code crate (green box with a file name); the gate (an arch over the conveyor);
         the cursor (macOS arrow, 64 px); the mark (rounded gradient square + "Tekigō").
MOTION:  enter expo.out 0.5–0.7 s; camera/flood power2.inOut 0.6–1.0 s; zoom-through power3.in 0.35–0.5 s then
         settle expo.out; whip 0.25 s with 16 px horizontal blur; stamp scale 1.4 → 1 back.out(1.8) 0.3 s;
         cells stagger 0.012 s; words 0.08 s; letters 0.04 s. Titles land and hold dead still.
TRANSITIONS (each caused by something on screen):
         s01→s02 endless zoom into one cell · s02→s03 digit-roll match cut · s03 glitch slices + RGB split ·
         s03→s04 colour flood · s05 3D camera flight, fly through the gate · s05→s06 zoom through the gate's
         light into the screen · s06→s07 iris from the click · s07 split-flap cell flips · s07→s08 dive into a cell ·
         s08→s09 blueprint wipe · s09 whip pans between design boards · s09→s10 20 tiles morph into the mark.
SHOTS:   (opening rebuilt: s01 0–9 part 1 scale and delay · s02 9–17.4 part 2 what municipalities must do · s03 17.4–26 part 3 what is missing; later scenes retimed, see index.html)
         s01 0–6     wall of 34,366 cells; counters 1,788 / 34,366; "One national spec"; push into one cell
         s02 6–12    the cell opens into ID plate 0270203; digits roll; "Every function has a number"
         s03 12–22   spec sheet scrolls; 383 → 406, +65 / −42; glitch; quote 対象外; "Who checks the functions?"
         s04 22–26   green flood; "Tekigō" + 適合 = conformance
         s05 26–40   3D factory: 8 stations light in order; "The vision: AI builds every phase"; camera stops at 5;
                     "One checkpoint: spec conformance"; Security tag; fly through gate
         s06 40–48   real import screen; jidou-kit folder flies in; cursor clicks Read; "Import the whole source"
         s07 48–60   94 cells flip into the real map; 85 % counts; 80 / 4 / 2 / 8; "Every step, colored by evidence"
         s08 60–72   click a red cell → real flow diagram + inspector "No code mapped"; then green: 0270203,
                     18 witness tests; "Evidence, not a guarantee"
         s09 72–82   blueprint boards: CI · spec versions in Git · auto-update · 20 business areas
         s10 82–90   20 tiles → the mark; new Tekigō logo (docs/tekigo-logo.png: check-mark T + wordmark); "Evidence for every 機能ID"; hold; no URL 2.5 s
BANNED:  black void with small floating things; glow, bloom, particles; purple/blue gradients; glass cards;
         cream paper + serif; three cards in a row; every element fading up; titles drifting after landing;
         logo docked in a corner; HUD corner brackets; any number not in FACTS; "certified", "guarantee", "live".
QA:      2.5 (34,366 legible), 8 (0270203 huge), 16 (406 + diff), 19.5 (quote), 24 (name), 31 (8 stations),
         36 (gate + label), 44 (import + folder), 54 (map + 85 %), 64 (red step), 69 (0270203 evidence),
         77 (blueprint board), 88 (end card).
SOUND:   Bundled effects on visible actions (whoosh on whips, pop on chips, glitch on the glitch, click on clicks,
         riser into the mark, impact on the mark). Music bed: Gemini Lyria 3.5, 120 BPM, trimmed to 90 s (assets/audio/music-lyria.mp3).
