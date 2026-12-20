# FarmWeave v0.13.1 — Encrypted local provider credential vault

## Included

- Added a local encrypted provider credential store.
- Windows protects the credential vault with current-user DPAPI; supported non-Windows installations use AES-GCM and a separate per-user key file.
- Added supervisor-only API routes to save and remove local provider credentials.
- Local vault credentials override server environment variables; `.env` remains a fallback for headless deployments.
- Provider catalog returns only credential presence/source metadata; secret values are never returned.
- Keys do not enter SQLite, audit logs or browser local storage.

## Verification

The vault and HTTP tests verify encrypted round trips, key rotation, tamper detection, provider configuration overrides, secret redaction, and non-persistence in SQLite. The host test environment was Linux, so the Windows DPAPI code path was reviewed and compiled but not executed on Windows during this release validation.
