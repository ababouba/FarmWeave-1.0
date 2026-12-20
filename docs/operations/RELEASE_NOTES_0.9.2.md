# FarmWeave v0.9.2 — Release Notes

**Date:** 2026-12-17

## Added
- Local first-run supervisor bootstrap with a one-time 24-hour terminal token.
- `SUPERVISOR` and `OPERATOR` local accounts stored in SQLite.
- PBKDF2-HMAC-SHA256 password storage with per-user random salt and stored iteration count.
- Eight-hour opaque sessions, hashed session/CSRF tokens, HttpOnly/SameSite=Strict cookies and login throttling.
- Supervisor account-management UI: create, deactivate and reset password.
- Self-service password change for both roles; current password is required, all existing sessions are revoked on success, and the user must log in again.
- Session revocation on deactivation/password reset and last-supervisor protection.
- Server-enforced supervisor gates for mission approve/reject, Robot Connect integration review and Software Dispatch Inhibit release.
- Operator remains able to create observations, run approved simulator work, reconcile `UNKNOWN` outcomes and activate the software inhibit.
- Authenticated-user attribution for mission, safety and account audit events.
- SQLite schema v10 and v9-to-v10 migration.
- Arabic runbook, ADR-030, updated MVP matrix, progress report and test report.

## Security hardening
- CSRF checks apply to every unsafe API method, not just POST.
- Strict loopback Host validation and loopback-only server binding; non-loopback bind is always rejected.
- CSP now explicitly sets `object-src 'none'`.
- Added tests for expired sessions, role enforcement, password-reset/self-change revocation, rate limiting, Host validation and non-POST CSRF.

## Packaging and delivery
- Removed two raster copies after SHA-256 confirmed they were byte-identical to the canonical source image. The original logo image is retained once; original design prompt/reference text remains in the source vault.
- Release is distributed as ZIP and TAR.GZ, with SHA-256 sidecars and an independently testable extracted package.

## Verification
- Python unittest: 158 passed.
- Node.js frontend smoke tests: 40 passed.
- Python compileall and JavaScript syntax checks: passed.
- Live local WSGI process: first-run bootstrap, auth status, login/session, supervisor account creation, RBAC and CSRF tested.
- Archive integrity, extraction, SHA-256 and extracted-tree test suite: passed.

## Not delivered
- No physical sensor or UGV/AMR driver, no device cryptographic identity, no field pilot, no physical E-stop/Safety PLC, no production TLS/MFA/SSO, and no authenticated machine-to-machine credentials. MVP acceptance remains **NOT ACCEPTED**.
