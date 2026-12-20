# FarmWeave v0.13.2 — Credential UI and page visibility repair

## User-visible changes

- Added the missing supervisor-only API key form in Model Gateway.
- Added a direct Settings shortcut to Model Gateway.
- Added clear DEMO and OPERATOR explanations so users understand why key management is unavailable to them.
- Added three-language labels and help text.
- Provider key input is password-masked and cleared after the save attempt. Saved secrets are never sent back to the browser.

## Security changes

- Provider credentials are stored in the encrypted local vault (Windows current-user DPAPI; AES-GCM on supported non-Windows systems).
- Local vault entries override `.env`; `.env` remains supported as a headless deployment fallback.
- Provider catalog, model discovery and usage metadata endpoints are supervisor-only when authentication is enabled.
- DEMO cannot read provider catalogs/model lists, save/remove credentials, or call external model providers.

## Visibility and regression fixes

- Added a regression test that walks all 11 sidebar `data-page` entries and verifies that each renders its own page title.
- Existing sidebar event-delegation tests remain enabled for Workspace, Intelligence and System navigation groups.
- Updated old v0.13.0 documentation that incorrectly stated there was no credential UI or encrypted local vault.

## Upgrade

1. Stop the previous FarmWeave process.
2. Back up `data/farmweave.sqlite3`, `.env`, and `data/provider-credentials.vault` if it already exists.
3. Extract v0.13.2 to a clean directory.
4. Preserve your existing `.env` file; do not replace it with `.env.example`.
5. Transfer your database and other required local data. On Windows, the provider vault remains usable only under the same Windows user account that created it.
6. Start `start_windows.bat`, sign in with Supervisor, then open Settings → Configure AI provider credentials.

This release remains a local evaluation release. No real provider API key or physical device was used for release tests.
