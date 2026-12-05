# jidou-kit: synthetic 児童手当 intake checker (児童手当 v1.1, general)

Python 3.9+, stdlib only, offline. Synthetic structured JSON in and out: no names, addresses, My Number or images.
Product code (`jidou_kit/`) never imports `oracle` or `app`. The prover denies those imports when it runs the SUT.

```bash
cd jidou-kit && HOME=$(mktemp -d) python3 -m unittest -v          # from the repo checkout
python3 -m app.contracts Mapping jidou-kit/mapping.json            # from the repo root
./run.sh prove --spec v1.1 --sut jidou-kit --municipality general --out /tmp/v.json
```

## Layout (one module and one test file per work item)

| Path | Owner | What |
|---|---|---|
| `jidou_kit/core.py` | 027-1.1 (foundation) | Shared rules, law loading and the 申請管理 envelope. **No 機能ID citations; do not edit from other lanes.** |
| `jidou_kit/law.json` | 027-1.1 | Exact copy of `params/jidouteate_law.json`. Every legal number comes from here. |
| `jidou_kit/intake.py` | 027-1.1 | 1.1 認定請求受付 (0270195–0270210, 0270365–0270370) |
| `tests/test_intake.py` | 027-1.1 | Its tests |
| `tests/law_cases.json` | 027-1.1 | Hand-derived amount (62) and intake (20) table cases, copied from TK-2 `oracle/cases.py` |
| `tests/applications/I01..I20.json` | 027-1.1 | Copies of `data/fixtures/applications/` (the 申請管理 samples) |
| `mapping.json` | all lanes | One entry per 機能ID. Each lane adds only its own IDs |

A new work item adds `jidou_kit/<module>.py` and `tests/test_<module>.py`. It puts `# 機能ID: <id>` on its own
functions (wrapping core where it needs a rule) and on its tests, and adds its IDs to `mapping.json`.

## `jidou_kit.core` public API

Dates are `YYYY-MM-DD` strings (or `datetime.date`). `law=None` means the bundled `law.json`.

| Function | Returns |
|---|---|
| `load_law(path=LAW_PATH) -> dict` | the law parameter file (cached) |
| `law_value(name, on, law=None)` | value in force on `on` (`None` if abolished). Raises `OutOfDomain` before the first entry |
| `law_value_or_none(name, on, law=None)` | the same, `None` instead of `OutOfDomain` |
| `reform_date(law=None) -> date` | 2024-10-01, read from `third_child_sibling_rule` |
| `to_date(value) -> date`, `month_start(value) -> date` | date helpers |
| `age_reached_on(birth, n) -> date` | the day age n is reached: the day before the nth birthday (29 Feb handled) |
| `fy_end_of_age(birth, n) -> date` | N歳に達する日以後の最初の3月31日 |
| `is_child(child, on, law=None) -> bool` | 児童 (up to the FY end of `child_until_fy_end_of_age`) |
| `is_payable(child, on, law=None) -> bool` | 支給対象 (up to the FY end of `payable_until_fy_end_of_age`) |
| `counted_older_sibling(child, on, law=None) -> bool` | supported 兄姉等 in the 18–22 window, post-reform only |
| `counted_children(household, first, law=None) -> list` | 算定対象 children, oldest first (`first` = the month's 1st) |
| `child_rate(child, rank, first, law=None) -> int` | per-child rate by age band and birth order |
| `income_status(household, first, law=None) -> str` | `none`, `under`, `tokurei` or `over` (pre-reform income limits) |
| `explain_month(household, as_of, law=None) -> dict` | `{month, regime, income_status, children: [{id, rank, payable, amount}], total}`. Equals `oracle.explain` |
| `income_certificate_year(as_of) -> int` | the year whose 1 January decides the 所得証明書 (Jan–Apr: the previous year) |
| `required_document_types(household, as_of, law=None) -> list` | sorted document types. Equals `oracle.required_documents` |
| `document_label(doc_type, as_of, law=None) -> str` | `label_ja` in force on `as_of` (else the latest one defined) |
| `check_documents(application, as_of, law=None) -> dict` | `{status: accept\|hold, missing}`. Equals `oracle.check_application` |
| `parse_envelope(envelope) -> (shinsei, application, as_of)` | validates `docs/contracts/SHINSEI-ENVELOPE.md`. Raises `EnvelopeError` |
| `jichitai_comment(missing, as_of, law=None) -> str` | `不備書類種別: t（label） / t（label）`, or `""` when nothing is missing |
| `shinsei_response(result, as_of, law=None) -> dict` | result + `shinsei_status` (完了 \| 要再申請) + `jichitai_comment` |

Exceptions: `OutOfDomain(ValueError)` for a date before the verified law, and `EnvelopeError(ValueError)` for an
envelope that breaks the contract.

## `jidou_kit.intake` (1.1 認定請求受付)

- `process_envelope(envelope, ledger=None) -> (response, ledger)` is the intake checker. On `hold` it registers the
  返戻・保留 with the missing types and stores the notice. It never approves.
- `check_application(application, as_of)` is the 0270203 oracle entrypoint, and `monthly_amount` / `explain` serve
  0270201.
- `judge_15day_rule(event_date, submitted_date, manual=None)` is 0270199, and `import_online_application(ledger, envelope)`
  is 0270202.
- `render_hold_notice(hold)` is 0270204, and `render_hold_info(hold)` is 0270209.
- `IntakeLedger` covers 0270196 (`register_claim`, `update_claim`, `delete_claim`, `get_claim`) and 0270200 (`set_dates`).
  It also covers 0270203 (`register_hold`, `record_submission`, `release_hold`, `record_reminder`) and 0270210
  (`withdraw`), plus the optional lists and letters (0270197, 0270198, 0270205–0270208).

## Workflow operations

`Madoguchi.dispatch` also accepts revision and termination filings, unpaid claims, recipient changes, annual declarations, payment adjustments, failed transfers, suspensions and payment reports. Each window holds its own ledgers. A recipient enrolled through `decide` with a filing classification becomes available to these operations. Paper and online filings retain their source references. The host can configure required document types for each filing through `Madoguchi(required_documents=...)`.

Electronic output returns a structured document. Passing `deliver=True` requests delivery to its designated recipient or agency. The host configures the destination-to-receiver mapping through `mailboxes`. The supplied `exchange.Mailbox(address, database_path)` acknowledges a document after committing it to the receiver's SQLite inbox. Its receipt identifies the destination and the SHA-256 digest of the document. Repeated delivery of identical content returns the same receipt.

For tracked post, `decision_notice` accepts `post=True`. Configure the print receiver under `agency/print` and the carrier's trusted, read-only event directory through `postal_receipts`. Carrier events are named `<dispatch_id>.json` and identify the dispatch, addressee and status. A delivered event also includes a tracking reference and delivery date. A print acknowledgement leaves the notice awaiting delivery.

Use `certification_export(receipt_no)` after approval to prepare the resident-register record. For an active online hold with a registered addressee, `render_hold_notice(receipt_no, deliver=True)` sends the outstanding document list. `annual_review_notice(rid, form, deliver)` prepares a continued-eligibility notice following an unchanged review, or a termination notice following an income-based termination. The destination comes from the ledger.

The fixed-reference import replays the synthetic journeys in `workflow-scenarios.json` alongside fresh Codex tests. Each check names an activity, a JSON Pointer within its result, and an expected value. Earlier operations establish the starting state. Delivery checks compare the returned receipt to a document received by an isolated test inbox. The suite does not simulate postal carrier confirmation.

## Proving law-linked IDs

The prover blocks `oracle` imports inside the SUT. Tests cited in `mapping.json` for a law-linked ID therefore
compare the code to hand-derived expectations (`tests/law_cases.json`) and must call the mapped `entrypoint`. Under
sabotage a test must *fail*, not error. `OracleAgreementTest` runs the full comparison against `oracle.jidouteate`
from the repository checkout and is deliberately left out of `mapping.json`.
