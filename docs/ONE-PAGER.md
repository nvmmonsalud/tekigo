# Tekigō (適合): prove every 機能ID

**c0mpiled-15 · Dec 5 · YC RFS: AI for City Hall** · working name

## One line
> Japan's national spec for city systems numbers every function. Tekigō builds to those numbers and proves each
> one. When the spec changes, it sends agents back only to the IDs that changed, then re-proves.

## The problem
- 34,366 municipal systems had to move to one national spec; **10,013 missed the deadline**, mostly because
  vendors ran out of engineers.
- The specs keep moving: **115 revisions** so far (secondary source, CLAIMS). The 児童手当 spec alone went from 383 to 406 IDs in one revision
  (+65 / −42).
- The **city is legally responsible** for proving each required ID is implemented and nothing else is. The
  national test tool checks data formats only. Functional conformance is checked by hand, ID by ID.

## The 90-second demo
1. The official 児童手当 spec (v1.1) goes in. Paperclip agents build the module; every function cites its 機能ID.
2. The card: one row per ID, green when proven (tests pass and every planted bug is caught).
3. v2.0 lands, the real October 2024 reform. Tekigō diffs it, flags the touched IDs STALE, and re-issues work only for those (31 of 54 on Dec 5).
4. The catch a text diff misses: `0270201`'s wording didn't change, but the 3rd-child amount went to 30,000円.
   Its old proof goes **stale**, and the card shows it.
5. A planted violation (a forbidden × function, a dropped ◎) turns red with its exact ID.

## Why us
- We already built Aftershock (a preregistered real-repo result): contracts as code, a fixtures-only
  result card, an offline replay agent.
- We run a 10-agent software factory on Paperclip; the "How" is a real org chart, not a slide.
- The data is in the repo, from the government, with checksums.

## Who pays
Vendors short of SEs (the same vendors the government is surveying this month), then cities.

## Contact
`<add>`
