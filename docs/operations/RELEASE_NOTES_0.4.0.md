# FarmWeave 0.4.0 — Mission runtime hardening and reconciliation

**Release date:** 2026-12-16  
**Architecture:** Modular monolith · Python WSGI · SQLite · HTML/CSS/Vanilla JavaScript

## Added

- Strict validation of synchronous Robot Adapter acknowledgements and execution receipts.
- Exact ordered execution sequence `RUNNING → COMPLETED`; unique IDs; timezone-aware chronological timestamps; bounded JSON payloads.
- FarmWeave-level dispatch idempotency: duplicate requests never invoke the adapter again.
- Startup recovery for in-flight command records left by an interrupted process.
- First-class `UNKNOWN` mission presentation and a dedicated **Needs reconciliation** filter.
- Manual reconciliation API and UI with only three choices: block, mark failed or keep unknown.
- Explicit unverified evidence labeling for operator-supplied references.
- English, Chinese and Arabic translations for the new workflow.

## Validation

- 58 Python tests passed.
- 11 JavaScript frontend smoke tests passed.
- Python compilation and JavaScript syntax checks passed.
- HTTP tests cover dispatch, repeated requests, unknown outcomes, reconciliation, missing references and retry blocking.
- Restart recovery is tested by reopening a service on an existing database with a persisted in-flight command.
- No physical robot, protocol driver, physical completion evidence or automatic retry was added.
- Automated Chromium visual click-through remains unavailable in the current build environment; the user has previously confirmed that the browser app launches and renders locally.

## Upgrade

Extract the new release to a separate folder. Copy `data/farmweave.sqlite3` from the previous release only after making a backup. Schema remains v3 in this increment; no database migration is required. Start using `start_windows.bat`.
