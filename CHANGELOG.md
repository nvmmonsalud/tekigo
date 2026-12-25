# Changelog

## Unreleased

- Added `design-system/`: components for the dashboard (not yet applied to it), restyled to the Digital Agency Design System (DADS) v2.18.3. DTCG tokens, generated CSS variables, `tk-*` component classes and a static preview. Status colors map to DADS Chip Label (Filled 1) families. Layout stays Tekigo's own.

- Added the Tekigō film and promotional video projects with their editable compositions, media assets and 90-second renders.

- English headings, labels and controls in the workflow workspace now use the bundled Inter variable font in place of system fonts, including in standalone reports.

- The workflow dashboard, source reader and experimental document editor now show one language at a time. The first visit defaults to English. A top-right selector switches between Japanese and English, remembers the last manual choice, and preserves the current selection and form edits. The bundled checklist includes English summaries for all 406 requirements.

- Added a transparent [Tekigō logo](docs/tekigo-logo.png) combining the initial T with a verification mark.
- Replaced the gradient square and brand text in the upper-left corner of the source workspace homepage with the Tekigō logo.

- Moved the shared functions panel and feature checklist below the workflow graph into the Function checklist tab. Selecting a business filters both lists on that tab.

- Extended jidou-kit with hold-notice delivery, resident-register certification output, and notices for unchanged or ended annual eligibility. Added evidence mappings for both unpaid-decision notice steps and the new operations.
- Reimports now replay jidou-kit’s saved functional journeys alongside freshly designed AI cases. Saved assertions run against the selected snapshot, identify their terminal operation, and check electronic delivery against isolated test inboxes. Reports distinguish saved checks from fresh AI cases.

- Import and document forms now fetch a fresh session token before submission, so an open page can submit after a local server restart. API errors return JSON and the forms show a readable status for unexpected HTML responses.

- Local source imports now ask Codex to design functional scenarios against the selected business reference and execute their assertions on a temporary product snapshot. Activity reports include the expected and actual results. The CLI retains explicit static-only and existing-suite modes.

- Added automatic product-test measurement for each pull request and a downloadable workflow evidence report tied to its head commit and fixed reference. The new activity lookup command explains saved verdicts, witness tests, missing mappings, required outcomes and evidence limits.

- Extended the child allowance product across revisions, terminations, unpaid claims, recipient changes, non-filing decisions, deductions, disbursements, transfer retries, payment holds and statistical reports. The fixed 94-activity workflow now has 80 confirmed activities, up from 14. Recipient inboxes acknowledge electronic output after storage. Postal delivery of approval and rejection notices remains unverified pending carrier evidence.

- Redesigned the workflow dashboard and source page. A light top bar, underlined tabs and one summary card with a coverage bar replace the dark header and four stat cards. Workflow nodes are white cards with a status stripe, and the step inspector stays in view while scrolling. The source page now says Tekigō reads the target folder (参照 / Read source) instead of importing it, and the reference workbook is labelled 基準 / Baseline.

- Isolated document preparation and source import under `/documents`. The standard import screen, CLI and comparisons use the fixed child allowance reference. Experimental source imports use the approved documents. Excel rows generate the feature checklist, PDF recognition proposes editable workflow activities and dependencies, and approval publishes a reusable document version. Each source snapshot and its test reruns use the same version.

- Simplified the import page and workflow dashboard. The import page is a single form: pick a folder (shows its name and file count), choose a business, then import. The dashboard drops explanatory text that repeated the interface and the Highlight menu, since the status cards already filter. Revision and SUT hashes are shown on hover. Common has no workflow, so selecting it hides the Workflows tab and shows the function checklist with shared functions.

- Removed the Code inventory tab from the workflow dashboard. The navigation now contains Workflows, Function checklist and Changes.

- The Function checklist tab now opens directly to requirement rows and their status. Source references and test witnesses are available under Evidence, and the Workflows tab groups shared function names in a collapsed section.

- Changed the function checklist baseline from declared implementation IDs to all 406 v2.0 specification IDs. Each business now shows located, missing, unresolved, declared and non-adopted implementations with a status filter, independently of test execution.

- Added Common to business selection. Each business now lists shared implementation functions, source callers and tests that observed each caller-to-function relationship. Older imports show source evidence until measured again.

- Implemented approval and rejection notices for feature 0270400. The review ledger renders the registered decision on the general or facility form. Workflow steps 2.14 and 2.11 now have separate tested outputs.

- Added a shared business selector to imports and reports. Selecting a business now shows its workflow, activity counts, applicable cases and implementation checklist together.

- Online intake now checks the documents before registering the claim, matching reference steps 2.2–2.4. Standalone online import still registers the claim directly.

- Changed the function checklist from reference workflow activities to the imported implementation’s feature IDs, source references and cited test evidence. Business activity criteria are available in the workflow diagram.

- The import form now opens the new coverage report directly. Removed the history list from the form and moved the trusted test command into indexed reports.

- Added a functional checklist for all 94 activities with acceptance criteria for 36 branches. The graph can now show a single case, its observed order, missing business results, unobserved outcomes and unexpected branches.
- Added measured intake cases for complete and missing documents and a separate fault-injection case. Manual imports accept per-source function mappings and ordered case evidence. Comparable imports report mapping, coverage and case changes. Non-Python imports now include an inventory and the workflow checklist.

- Build and revision work items now require generated files and filenames to be free of Chinese. English is the default for authored text, with Japanese used for product terminology and Japanese-language content.
- Added a source-only import workspace and CLI. Every imported source snapshot uses the same fixed child allowance workflow. Import history records the reference and source fingerprints. The repository-based report is labeled as the bundled example.

- Replaced the PDF previews and case-specific intake display with a Japanese–English coverage dashboard. All 94 business activities across eight workflows are native, selectable nodes with branch relationships and evidence-based colors.
- Added a reproducible whole-product test report and a reverse index from product functions to business activities. Composite operations and decision-specific outcomes retain separate coverage evidence.
