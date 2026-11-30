# Judge Q&A (prepared answers)

1. **"Isn't this speccheck / SoloTrace for Japan?"** Yes on the mechanism, and we credit them. The product is the
   regime: ◎/○/× per municipality type, the whitelist rule, per-ID 適合基準日, and law-parameter staleness.
   No generic tool knows that `0270201` went stale in October 2024.
2. **"Fujitsu already automates law changes."** For Fujitsu's own packages. The city is the party legally
   responsible for conformance and it has no independent check; that's our seat.
3. **"Who pays?"** Vendors first: the procurement specs (e.g. 釧路市) make them submit per-ID proof, and they're
   the ones short of SEs. Cities second.
4. **"Agents wrote the code AND the tests. Circular?"** The verdict comes from a deterministic prover. Law-linked
   IDs are checked against an independent oracle with cited amounts, and every pass must also kill planted mutants.
5. **"How many IDs are really testable?"** Measured on our slice: _N proven, M located_ (Day). Capability IDs
   are reported as LOCATED, never PROVEN.
6. **"Did you find errors in the government's own spec?"** Checked against the official PDFs (TK-3,
   `docs/AUDIT-unlogged-removals.md`, page-cited): **3** active v1.1 requirements (incl. `0270212`, the income-limit
   check) vanish from v2.0 with no 削除 entry, and `0270311` is logged 削除 but still in the body. Our first count
   said 6; the PDF audit corrected it to 3, which is the method working. Never say 6.
7. **"Pre-event code?"** The README lists the split; tag `pre-event`. The product module was built on the day.
8. **"Why does this need agents at all?"** It doesn't for the proof; that's the point. Agents do the building and
   rebuilding (the SE shortage); the proof stays deterministic.
9. **"Why Japanese data in front of English judges?"** It's the real thing, with checksums. Every ID on the card
   has an English gloss.
10. **"What's next after the hackathon?"** Twenty businesses share the same ID scheme, so the next business is a
    config file. Then the 適合基準日 calendar: tell each city what goes stale next.
11. **"Is a local model enough?"** The prover needs no model. The factory can run on any model; air-gapped is
    possible because the verdict doesn't depend on one.
12. **"Cost per verified outcome?"** _$X per PROVEN ID_ (Day, from Paperclip run costs).
