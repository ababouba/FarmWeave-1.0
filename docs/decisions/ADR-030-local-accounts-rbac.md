# ADR-030 — Local accounts and role-based authorization

- **Status:** Accepted for local-only 0.9.2
- **Date:** 2026-12-17

## Context

The MVP blueprint requires distinct human operator and supervisor responsibilities. Earlier 0.9.x builds used a single implicit local actor and therefore could not demonstrate server-enforced separation of approval and operational responsibilities.

## Decision

Implement local accounts with two roles (`OPERATOR`, `SUPERVISOR`) in SQLite. Passwords are stored using PBKDF2-HMAC-SHA256 with unique random salts and stored iteration counts. Bootstrap of the first supervisor uses a one-time random token with a 24-hour expiry. Sessions are random opaque tokens stored by SHA-256 hash and expire after eight hours. CSRF tokens are also hashed at rest and required on all unsafe API methods. Login failures are rate-limited by a hashed username/IP bucket.

Authorization is enforced in the WSGI API layer, not only by hiding UI actions. Supervisors manage accounts, approve/reject missions, review Robot Connect integrations and release the local software dispatch inhibit. Operators can submit records, dispatch only approved simulator work, reconcile uncertain simulator outcomes and activate the software inhibit. Password reset/deactivation/self-service password change revokes active sessions. A user changing their own password must provide the current password and then authenticate again.

The local server is strictly loopback-only. Host validation rejects non-loopback Host values. No remote binding override is supported in this release.

## Consequences

- The application can now exercise operator/supervisor separation locally.
- Existing v1–v9 database records are preserved through schema v10 migration; the first supervisor must be created after upgrade.
- Browser UI and API support local account creation, deactivation, supervisor password reset and self-service password change for both roles.
- Account actions, mission decisions and software-safety changes are associated with authenticated local users in the audit trail.

## Explicit non-goals / limitations

This ADR does not implement TLS, MFA, SSO/OIDC/SAML, external directory integration, production secrets vault, machine credentials, authenticated device identity, secure remote deployment or a certified safety control. It is not sufficient for a networked farm deployment. The session cookie cannot be marked `Secure` on the current local HTTP loopback server; remote access is refused.


## Amendment — v0.13.3 first-account enrollment

The original one-time bootstrap token is removed for the local single-machine workflow because it caused avoidable first-run lockout. The first local account is now created through the browser setup page without a token and is assigned `SUPERVISOR` atomically. The endpoint remains restricted to loopback Host/Origin values, runs only while no active account exists, and cannot create a second initial account. Password hashing, session expiry, CSRF, login throttling and server-side RBAC remain unchanged. This is a local development/workstation convenience, not a recommended remote or multi-tenant production enrollment design.
