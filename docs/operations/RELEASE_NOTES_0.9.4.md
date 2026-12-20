# FarmWeave v0.9.4 — Release notes

## Guest simulator entry

- Adds a prominent guest action before the bootstrap/login fields; users can explore the local simulator without a first-supervisor token or stored account.
- Guest sessions are in-memory, expire after eight hours or process stop, are CSRF-protected, and are revoked at logout. Guest data persists in SQLite after sign-out.
- Guest access is limited server-side to the built-in simulated sensor/agent/robot workflow. External device ingress, physical integration evidence changes, account management, external agent calls, non-mock remote model calls and release of the Software Dispatch Inhibit are blocked.
- Guest sessions are limited to 64 concurrent in-memory sessions per server process.
- Demo action is placed before the setup/login form and localized in English, Simplified Chinese and Arabic.

## Reliability and verification

- Adds `tools/verify_local_demo.py` to reproduce an isolated temporary-database HTTP demo flow with no user data or physical device.
- Changes the WSGI `application` export to lazy initialization, preventing an extra service/database startup recovery during module import.
- Adds guest restrictions and lazy WSGI tests.
- No SQLite schema change; schema remains v10.

## Status

Local simulator testing is accepted for evaluation. Physical MVP remains **NOT ACCEPTED**: no real sensor or robot driver, cryptographic device identity, physical E-stop or field pilot exists in this release.
