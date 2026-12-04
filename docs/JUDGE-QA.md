# Judge Q&A (hostile questions, prepared answers)

Judges: Sean Grove (Linzumi) and Jamison Mercurio (GBrain). Every number below is a `CLAIMS.md` row, named in
[brackets]; `_X_` is a Day number read off the card or the Paperclip run, never estimated. Short answer first,
then the evidence. If the honest answer is "no" or "not yet", say it first.

## The proof

1. **"Isn't PROVEN just your own tests?"**
   No. The vendor's tests are necessary, not sufficient. For a law-linked ID, `PROVEN` also needs (a) the code to
   agree with an independent reference model of the law on fresh seeded households and dates the tests never saw,
   and (b) every applicable planted bug (mutant) to make the vendor's own tests fail. A suite that passes but
   would not notice the rule broken does not prove the ID. It is still **sampled evidence against the committed
   reference model**, not a proof for all inputs [Prover trust boundary paragraph]. Say the other half too: an ID
   with **no** law parameter is `PROVEN` on its cited tests alone (they pass, call the cited function and assert),
   and its card row shows **0 mutants, 0 oracle cases**. Mapped to a route or screen instead, it is `LOCATED`. So
   quote the law-linked count separately: of _N_ PROVEN, _K_ carry an oracle and mutants [Day row].

2. **"Your agents wrote the oracle AND the code. Isn't that circular?"**
   Partly, and we say so. Three things break the circle: the oracle's law numbers each carry a `source_url` and a
   verbatim quote (`params/jidouteate_law.json`); the oracle's contested rules were adjudicated by a different model
   family (TK-2b, NVM-318; the TK-8 review in `docs/reviews/` was same-family and says so); and the comparison runs in the prover's trusted supervisor, outside the
   system under test, whose executor is denied `oracle` imports [Prover trust boundary paragraph]. The F8 catch shows the mechanism: when the corrected
   oracle landed, it flagged our example system, **4 PROVEN → MISSING, 5 oracle mismatches**; fixed, **4 PROVEN,
   0 mismatches**. Caveat, always said with it: our agents wrote both sides, so it is not a third-party catch
   [Prover caught a real legal bug].

3. **"What does the prover NOT guarantee?"**
   Quote it: "`PROVEN` is sampled evidence against the committed reference model, under a cooperative SUT/trusted-host
   assumption … This is not certification or an OS sandbox." It does not detect a hostile vendor gaming its own
   test runner, it does not cover the interpreter and stdlib in `engine_hash` (F16), and it is only as right as the
   reference model [Prover trust boundary paragraph]. It never says "conformant" for an empty verdict or a crash.

4. **"So is this a certification?"**
   No. It's evidence a city or vendor hands to the people who certify (README, "What this does not claim").
   The national tool doesn't check functions at all: "機能標準化基準への適合性の確認は本試験の対象外" [National
   tool excludes functional conformance].

## The data

5. **"Why trust the government's spec text?"**
   Because it is what the city is legally held to: the city bears primary responsibility and nothing outside the
   list may be implemented [City bears primary responsibility; whitelist rule, 基本方針 §5.1.4]. We don't trust it
   blindly: the workbooks are the official files with SHA256s, and checking the official PDFs we found **3** active
   v1.1 requirements that vanish from v2.0 with no 削除 entry, plus `0270311`, logged 削除 yet still in the body
   [Unlogged removals]. Our first, workbook-only count was higher; the page-cited PDF audit corrected it, and the correction is committed. And where the plain-language page
   disagrees with the statute (children born on 1 April), the oracle follows the statute [Government plain-language
   page vs statute].

6. **"How big is the revision problem, really?"**
   One benefit, one revision: 児童手当 went from **383 live IDs to 406**, **+65 / −42** [児童手当 v2.0 has 406 IDs;
   v1.1 → v2.0 diff]. Across the country, **34,366** systems were in scope and **10,013 (29.1%)** missed the FY2025
   deadline [Systems in scope / missed the FY2025 deadline], mainly for lack of vendor engineers [Main cause of
   delay].

7. **"A text diff already shows what changed. Why do you need this?"**
   A text diff misses the case that matters: `0270201` has the same wording in v1.1 and v2.0, but the law behind it
   changed: from the October 2024 reform the 3rd child gets 30,000 yen a month [Oct 2024 amounts]. Tekigō links each ID to the law parameters it reads,
   so the revision marks it STALE anyway (`factory/revise_v1.1_v2.0.json`: "a law param it reads changed").

## The market

8. **"トヨクモ already does this, doesn't it?"**
   They do intake pre-review, and well: トヨクモクラウドコネクト「申請補助AI」 checks applications and is priced
   per check item, each rule configured by hand (`docs/TEAMMATE-IDEA.md` §1). We don't compete on reading
   documents. The difference: Tekigō builds the checks from the national spec's numbered functions and proves each
   one, then re-proves on each revision. We found no product that proves conformance per 機能ID; say "no product
   found", not "nobody does this".

9. **"Isn't this speccheck / SoloTrace for Japan?"**
   On the mechanism, yes, and the README credits them. The work is the regime: ◎/○/× per municipality type, the
   whitelist rule, per-ID 適合基準日, and law-parameter staleness.

10. **"Fujitsu already automates law changes."**
    For Fujitsu's own packages: 3 person-months → 4 h on 1 of ~300 change items, by their own claim [Fujitsu,
    vendor claim]. The city is still the party responsible for conformance and has no independent check; that's
    our seat.

## The build

11. **"Was code written before the event?"**
    Yes, and the README lists exactly what. Before: the spec extraction and diff tools, the contracts, the prover,
    the result card, the factory driver, the 児童扶養手当 dress rehearsal and the reviews (`docs/reviews/`). On Dec 5:
    the 児童手当 intake checker, its verdicts and the revision run. Tag `pre-event` marks the boundary; the git log
    and the Paperclip board are public.

12. **"Does it work on anything but your one benefit?"**
    Not yet, and we measured that. The dress rehearsal on 児童扶養手当 (442 IDs, 10-ID intake slice) went from
    downloading the official spec to a verified card in **340 s** (plan → card alone: **94 s**), on a recorded
    synthetic build, not an agent-built one, and the verdict is **NOT conformant, 0 PROVEN**: there is no 児童扶養手当
    oracle yet, and the card shows that instead of a pass. It also found **8** portability gaps (NVM-319)
    [Second-benefit dress rehearsal].

13. **"Why does this need agents at all?"**
    The proof doesn't, and that's the point: no model is on the verdict path. Agents do the building and
    rebuilding, which is where vendors are short of engineers [Main cause of delay].

14. **"How many IDs are really proven, and what did it cost?"**
    Day numbers: _N_ PROVEN, _L_ LOCATED, _P_ re-proved in _M_ min; $_X_ per PROVEN ID from the Paperclip run
    costs [Day row]. If a number isn't on the Day card: "we didn't measure it".

15. **"Why Japanese data in front of English judges?"**
    It's the real thing, with checksums. Every ID on the card has an English gloss, labelled model-written; it is
    the only model-written field.

## Do not say

"6 removals" · "certified" / "guaranteed conformant" · "nobody else does this" · any number not in CLAIMS ·
"live" over a recorded card. Full list in `pitch/DAY-PLAN.md`.
