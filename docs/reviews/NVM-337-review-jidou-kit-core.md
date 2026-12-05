# Independent review: NVM-331 foundation on main

Reviewed commit: `8eb03b06e7a5fd88491bfb8792d6289b839153de` (merged `f90c3d2`).
Reviewer: Integration Engineer, Codex/GPT family; implementation author: Claude family.
Date: 2026-12-05. Scope: `jidou-kit/jidou_kit/core.py`, `intake.py`, tests and mapping.
Read-only review; this uncommitted report is the only repository file added or changed.
No commit, push, PR, branch switch or change to another worktree. Neither excluded directory
(`factory/recorded/`, `examples/toy-sut/`) was opened.

No repository `AGENTS.md` exists at this commit or in the checkout's parent directories.
Read the supplied agent instructions, `specs/LANES.md`, `README.md`, `docs/ARCHITECTURE.md`,
`CLAIMS.md`, the foundation ownership rules in `jidou-kit/README.md`, and the envelope contract/schema.

## Reproductions and severity

Reproduction results precede severity judgements. `true` means observed on the reviewed,
unchanged implementation; F6 is a reproduced configuration omission, not a failing amount case.

| Finding | Reproduced | Severity | Result |
|---|---|---|---|
| F1 | true | HIGH | Re-registering a hold drops unresolved documents and permits release |
| F2 | true | HIGH | Completing a withdrawn hold resurrects the claim as 審査中 |
| F3 | true | HIGH | Automatic 15-day rule loses the next-opening-day extension |
| F4 | true | MEDIUM | An invalid application occupies its receipt number before validation |
| F5 | true | MEDIUM | Envelope validator accepts requests rejected by the authoritative schema |
| F6 | true | LOW | Known 15-day legal constant remains outside law parameters |

| Severity | Count |
|---|---:|
| CRITICAL | 0 |
| HIGH | 3 |
| MEDIUM | 2 |
| LOW | 1 |

## Top 3

### F1 — Reproduced: true. HIGH: replacement hold can erase an outstanding defect

At [intake.py:181](jidou-kit/jidou_kit/intake.py#L181), `register_hold` unconditionally replaces
`record["hold"]`. It does not reject an existing active hold or preserve its unsubmitted types.
[record_submission:195](jidou-kit/jidou_kit/intake.py#L195) and
[release_hold:202](jidou-kit/jidou_kit/intake.py#L202) check only the replacement.

Observed sequence: hold for `health_insurance_proof` and `income_certificate`; register another
hold containing only `income_certificate`; submit that certificate. The claim becomes `審査中`,
with a release date and no record of the still-unsubmitted insurance proof. It also disappears
from the active hold list. This violates the stated no-defect-left release invariant and makes
downstream review unsafe. The intake lane itself does not approve benefits.

The prover nevertheless returns **0270203 PROVEN**, 2,080 oracle cases and 7/7 mutants killed.
Its mapped oracle entrypoint is the document-set checker, not a ledger transition
([mapping.json:65](jidou-kit/mapping.json#L65)). The cited lifecycle test covers only one hold
([test_intake.py:65](jidou-kit/tests/test_intake.py#L65)).

Specific fix: reject a second active hold, or implement an explicit audited correction operation
that preserves unresolved defects unless their removal has a recorded justification. Preserve
the old hold history. Add this replacement/submission sequence to the cited 0270203 tests and
assert that insurance remains outstanding and status remains `認定保留`.

### F2 — Reproduced: true. HIGH: withdrawn claims return to review through hold release

[withdraw:231](jidou-kit/jidou_kit/intake.py#L231) marks a claim withdrawn but leaves its active
hold available. [_active_hold:216](jidou-kit/jidou_kit/intake.py#L216) checks only whether the hold
was released. After the final submission, [release_hold:206](jidou-kit/jidou_kit/intake.py#L206)
unconditionally sets `STATUS_REVIEW`.

Observed sequence: hold for two documents; withdraw; record both submissions. Result:
`status == "審査中"` while `withdrawal` still contains the withdrawal date and reason.
The existing withdrawal test only checks that creating a *new* hold is rejected
([test_intake.py:224](jidou-kit/tests/test_intake.py#L224)). Both **0270210 and 0270203 remain PROVEN**.

Specific fix: enforce allowed claim states in submission/release/reminder/notice operations.
Keep withdrawal terminal unless there is an explicit authorized reopening operation; either reject
later hold updates or retain them as history without changing the withdrawn state. Cite a
withdraw-while-held regression under both affected IDs, including direct `release_hold`.

### F3 — Reproduced: true. HIGH: automatic deadline ignores closed-office extensions

[judge_15day_rule:65](jidou-kit/jidou_kit/intake.py#L65) always compares against `event + 15 days`.
There is no municipality calendar or deadline adjustment.

Observed: `judge_15day_rule("2024-05-31", "2024-06-17")` returns
`automatic=False`, `deadline="2024-06-15"`, `payment_start="2024-07"`.
15 June 2024 was Saturday. Under the published next-opening-day rule, a normal Monday
17 June submission remains timely and payment starts in June, not July.

Primary operational source, read during this review:
[甲府市: 児童手当, §3 新規認定請求](https://www.city.kofu.lg.jp/kosodate/shien/teate/jido/index.html):
「休み明けの開庁日を15日目とします。」
[さいたま市の申請FAQ](https://www.city.saitama.lg.jp/faq/001/003/001/p110548.html)
independently states the same handling. These support the municipal deadline finding;
this report does not infer every municipality's calendar from them.

The ordinary inclusive boundary is correct: event 20 October, submission 4 November is
15 days and timely; 5 November is late. Manual `True` can correct the result, but the mandatory
0270199 *automatic* judgement is incomplete. The two cited tests cover elapsed days and manual
override only ([test_intake.py:160](jidou-kit/tests/test_intake.py#L160)); **0270199 is PROVEN, 0/0 mutants**.

Specific fix: take a verified municipal opening-day calendar/deadline policy, adjust the final
day before comparing submission, and retain both raw and adjusted deadlines for audit. Add
Saturday/Sunday/public-holiday/year-end and month-crossing cases. Keep manual corrections.

## Other findings

### F4 — Reproduced: true. MEDIUM: failed processing poisons retries

[import_online_application:312](jidou-kit/jidou_kit/intake.py#L312) inserts the claim before
[process_envelope:328](jidou-kit/jidou_kit/intake.py#L328) validates its household/documents.
Starting with fixture I01 and changing `submitted` to a string raises `ValueError`, but leaves
the receipt in `ledger.claims` with status `審査中`. Retrying the original valid I01 against that
ledger fails with `already registered`. An unsupported law date can similarly fail after insertion.

Specific fix: validate the entire request and compute its result/notices before inserting,
then commit the ledger changes together; alternatively roll back all changes on failure.
Test that invalid processing leaves the ledger unchanged and a corrected retry succeeds.

### F5 — Reproduced: true. MEDIUM: manual envelope validation omits schema constraints

[core.py:287](jidou-kit/jidou_kit/core.py#L287) omits the schema's constant operator ID;
[parse_envelope:319](jidou-kit/jidou_kit/core.py#L319) checks application keys but not its full schema.
[_validate_household:202](jidou-kit/jidou_kit/core.py#L202) and
[check_documents:274](jidou-kit/jidou_kit/core.py#L274) also omit required IDs and document uniqueness.

Four separate mutations to valid I01 all return `accept` / `完了`, although the committed
`tools.make_applications.validate` rejects each against `data/spec/shinsei_envelope.schema.json`:

| Request mutation | Authoritative schema rejection |
|---|---|
| `操作者ID = "REAL-USER"` | must be `SYN-OP-01` |
| Remove `household.id` | missing `id` |
| Remove first child's `id` | missing `id` |
| Duplicate a submitted document type | items not unique |

The schema wins over prose under §1 of `docs/contracts/SHINSEI-ENVELOPE.md`.
The cited rejection test at [test_intake.py:125](jidou-kit/tests/test_intake.py#L125) tests
different invalid fields, so **0270202 remains PROVEN**. This is contract drift, not an
authentication claim or proof that real personal data was processed.

Specific fix: implement all relevant request-schema constraints in the stdlib validator and
add a differential rejection table against the generated schema. Preserve the product rule
against importing `app` or `oracle`; the schema validator can be used in repository-side tests.
Reject before mutating the ledger (F4).

### F6 — Reproduced: true. LOW: known hard-coded 15-day policy is not versioned in params

[intake.py:15](jidou-kit/jidou_kit/intake.py#L15) explicitly declares `TOKUREI_DAYS = 15` outside
`law.json`. Neither law-parameter file contains a corresponding rule. That contradicts the
foundation's promise that legal numbers come from the bundled parameters. The adjacent comment
names Article 8(3), but provides no source URL/verbatim quote/effective date for this constant.
This was already flagged in the assignment; it is not a newly discovered numerical error.

Specific fix: introduce a sourced, effective-dated 15-day parameter in the owning params lane,
copy it to the bundled law file, and connect 0270199's law evidence to it. Source the calendar
extension policy separately. The correct current number alone does not fix F3.
Other embedded legal boundaries include the age-3 split (`core.py:139`), income-year May cutoff
(`core.py:167`) and certificate-year April cutoff (`core.py:230`); their present meanings are
described in the committed params, and no mismatch was reproduced for them.

## Reproduction command

Run from this worktree root. It writes no source files and asserts the observed defects;
passing assertions here confirm bugs, not correct product behavior.

```bash
TMPDIR=/tmp PYTHONDONTWRITEBYTECODE=1 python3 -B - <<'PY'
import copy, json, sys
sys.path[:0] = ['jidou-kit', 'tools']
from jidou_kit import core, intake
from make_applications import validate

no = 'SYN202410150099'
def held():
    l = intake.IntakeLedger()
    l.register_claim(no, {})
    l.register_hold(no, '2024-10-15', '書類不備',
                    ['health_insurance_proof', 'income_certificate'], '2024-10-15')
    return l

l = held()
l.register_hold(no, '2024-10-16', '書類不備', ['income_certificate'], '2024-10-16')
l.record_submission(no, 'income_certificate', '2024-10-17')
assert l.get_claim(no)['status'] == '審査中'
assert not any(d['type'] == 'health_insurance_proof'
               for d in l.get_claim(no)['hold']['不備書類種別'])
print('F1 reproduced: unresolved insurance proof erased')

l = held()
l.withdraw(no, '2024-10-16', '申出')
for doc in ['health_insurance_proof', 'income_certificate']:
    l.record_submission(no, doc, '2024-10-17')
assert l.get_claim(no)['withdrawal'] and l.get_claim(no)['status'] == '審査中'
print('F2 reproduced: withdrawn claim returned to review')

r = intake.judge_15day_rule('2024-05-31', '2024-06-17')
assert core.to_date(r['deadline']).weekday() == 5
assert r['automatic'] is False and r['payment_start'] == '2024-07'
print('F3 reproduced:', r)

base = json.load(open('data/fixtures/applications/I01.json'))['request']
bad = copy.deepcopy(base)
bad['application']['submitted'] = 'bad'
l = intake.IntakeLedger()
try:
    intake.process_envelope(bad, l)
except ValueError:
    pass
else:
    raise AssertionError('expected invalid application failure')
assert base['shinsei']['受付番号'] in l.claims
try:
    intake.process_envelope(base, l)
except ValueError as exc:
    assert 'already registered' in str(exc)
else:
    raise AssertionError('expected poisoned retry')
print('F4 reproduced: invalid import occupies receipt')

schema = json.load(open('data/spec/shinsei_envelope.schema.json'))
mutations = [
    lambda e: e['shinsei'].__setitem__('操作者ID', 'REAL-USER'),
    lambda e: e['application']['household'].pop('id'),
    lambda e: e['application']['household']['children'][0].pop('id'),
    lambda e: e['application']['submitted'].append(e['application']['submitted'][0]),
]
for change in mutations:
    e = copy.deepcopy(base)
    change(e)
    assert validate(e, schema)
    assert intake.process_envelope(e)[0]['status'] == 'accept'
print('F5 reproduced: four schema-invalid requests accepted')

law = json.load(open('params/jidouteate_law.json'))
assert intake.TOKUREI_DAYS == 15
assert not any('tokurei_days' in k.lower() or '15day' in k.lower() for k in law)
print('F6 reproduced: threshold is a module constant, absent from params')
PY
```

## Gate and scope checks

- `cd jidou-kit && TMPDIR=/tmp HOME=$(mktemp -d /tmp/nvm337-home.XXXXXX) PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v`:
  **27 passed**, including the two optional oracle-agreement tests. Used an explicit `/tmp`
  template because default `mktemp` targets a sandbox-denied macOS temporary directory.
  Apple's Python launcher printed a cache warning; tests completed successfully.
- `PYTHONDONTWRITEBYTECODE=1 python3 -B -m app.contracts Mapping jidou-kit/mapping.json`: **valid**.
- `PYTHONDONTWRITEBYTECODE=1 ./run.sh prove --spec v1.1 --sut jidou-kit --municipality general --out /tmp/nvm337-baseline.json`:
  exit **1**, expected for the incomplete slice. Summary: **8 PROVEN, 7 OPTIONAL_DECLARED,
  137 OPTIONAL_ABSENT, 188 MISSING, 0 FORBIDDEN_PRESENT, 0 UNVERIFIED**, total 340 in the
  prover's selected scope. The foundation's five not-adopted entries are among those 137.
  0270201: **806 oracle cases, 11/11 applicable mutants killed**.
  0270203: **2,080 oracle cases, 7/7 killed**.
- All 15 implemented mapping refs and their cited test functions have the corresponding
  AST-bound ID. Every cited baseline test recorded at least one mapped-target call and
  one assertion. No assertion-free or never-calls-target test was found. These observations
  do not establish that assertions cover every requirement or state transition; F1–F5
  demonstrate behavior absent from the green evidence. No malicious-SUT containment bypass
  was attempted or established. The trusted-host/cooperative-SUT limit in CLAIMS remains.
- Bundled `jidou_kit/law.json` is byte-identical to `params/jidouteate_law.json`.
  The 62 amount tables and 20 intake tables pass. Additional 40 document probes match the
  oracle across 2024-10-01 and fiscal-year age caps, with supported/unsupported siblings.
  A supported 20-year-old with two younger payable children correctly changes the total
  from **20,000 in September to 40,000 in October 2024**, and is counted without `in_care`.
  This is agreement with the repository's legal model, not independent certification.
- No 0270201 amount/rank regression or 0270203 confirmation-document boundary mismatch
  was reproduced. The age window is fiscal-year based, not simply integer ages 19–22:
  an actual 18-year-old can qualify after the fiscal-year boundary. The implementation
  correctly uses supported older siblings and the post-reform rule. It does not demand
  a third child before requiring the confirmation, matching the explicit params note and
  [CFA attachment guidance](https://www.cfa.go.jp/policies/kokoseido/jidouteate/annai/).
  The board's frozen `as_of = 形式審査年月日`, accept→完了 and hold→要再申請 choices are respected.
- Five `not_adopted` declarations are honest for this synthetic SUT: 0270195 form printing,
  0270365 resident-record transfer data, 0270368 reservation searches, 0270369 preprinted
  reservation forms, and 0270370 reservation cancellation. All are optional for `general`;
  no hidden implementation was found. They declare omitted capabilities, not a legal
  exemption that would excuse a required ID.
- Static `app.prover.scan` found **zero handlers/routes** and no parsing errors. Current
  functions are a Python library, so no present whitelist violation was reproduced.
  Integration constraint: [prover.py:486](app/prover.py#L486) permits exact mapping
  `entrypoint`/`ref` strings, not every function bearing the same citation. For example,
  `process_envelope` cites three allowed IDs but is not their mapped ref; registering it
  later in `HANDLERS`/`ROUTES`, or adding a new `handle_*` wrapper without mapping that exact
  symbol, will produce FORBIDDEN_PRESENT. Adding an ordinary helper module alone will not.
  Re-run the full whitelist gate when the other lanes add entrypoints. This is a conditional
  integration note, excluded from severity counts.

Disposition: review complete; fix forward F1–F5, and carry the known parameterization item F6.
No product fixes were made under this read-only assignment.
