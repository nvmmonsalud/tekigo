# Review — tekigo-90s

Checked with `hyperframes check` (ok) and snapshots at the SPEC's QA frames.

**Fixed after the first look**
- The card rows were unreadable at full width (about 21 px text). They're now shown as a split crop of the same real screenshot: ID and state chip on the left, evidence columns on the right, with a ⋯ break. Text is about 2× larger.
- A duplicate element id (`s10-r2`) hid "Build" in the step rail during the Revise scene. Renamed.
- The red underline in the gap scene now sits under 対象外. Before, it floated after the quote.
- The scrolling spec rows covered the workbook header, and the +65 / −42 / 53 chips touched each other.

**Kept on purpose**
- The Japanese requirement text for 0270201 stays on screen for about 4–5 s, under the reading-time floor. It's set dressing for Japanese readers. An English badge ("text diff: no change") carries the point.
- The spec-row lists in s02 and s05 are texture (`data-layout-ignore`), not text meant to be read.

**Numbers.** Every figure is a CLAIMS.md row. The workflow scene uses docs/workflow-dashboard.md and is labelled
"Prototype, recorded replay". The film never says "certified" or "live", and never says it re-proves only the changed IDs.

**Sound.** The bed is a placeholder: the KURA score at 105 BPM, trimmed to 90 s with a 3.5 s fade. Scene cuts sit on its bars.
Loudness was not measured. Replace the bed with a Tekigō score before submitting.
