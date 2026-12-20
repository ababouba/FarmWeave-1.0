# FarmWeave v0.13.2 — Test Report

- Python: 281 tests passed across 28 isolated test-module runs.
- Python subtests: 80 passed.
- JavaScript: 68 tests passed.
- `compileall` for application, CLI and demo verification tool: passed.
- JavaScript syntax validation for all `web/js/*.js`: passed.
- Local guest DEMO end-to-end verification: passed.
- All 11 sidebar routes verified against their own page renderer and title.
- Provider credential API: supervisor RBAC, DEMO denial, secret redaction, encrypted vault storage and no SQLite/audit secret persistence verified.

The combined pytest process did not terminate reliably in this build environment, so the Python modules were run individually. No assertion failures were reported in those module runs. No live external provider credentials or physical devices were used.
