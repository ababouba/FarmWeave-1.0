# FarmWeave v0.9.1 — Release Notes

**Release date:** 2026-12-17  
**Schema version:** 9  
**Python requirement:** 3.10+  
**Runtime dependencies:** Python standard library only

## Added

1. Persistent local Software Dispatch Inhibit, new Safety workspace page and audit events for operator enable/release. Mission preflight now has fifteen checks and re-reads the inhibit inside the command-reservation transaction.
2. SQLite online backup, manifest SHA-256 verification, integrity and foreign-key checks, retention and guarded atomic restore with a rollback backup. Restore migrates supported old databases to schema 9.
3. Model Gateway reachability probes for OpenAI-compatible `/models` and Ollama `/api/tags`. No prompt or observation is sent; credentials remain server-side.
4. External REST test-agent client with strict advisory response contract, endpoint restrictions, timeout/size limits, no redirects and a local deterministic loopback-only stub.
5. Arabic backup, model-probe, external-agent, safety and MVP acceptance documentation, plus JSON Schema contracts.

## Changed

- Schema version increased from 8 to 9; previous database records are preserved. New installations default to dispatch enabled.
- UI build/version label updated to 0.9.1.
- `.env` settings may be read from the project root; process environment variables take precedence.

## Verified behavior

- New dispatches are blocked while the software inhibit is active; existing accepted commands are not claimed to be stopped.
- External REST agent output can only be `NO_ACTION` or `PROPOSE_INSPECTION` for `inspect_zone`; it cannot issue commands or approve missions. Candidate remains UNVERIFIED and disconnected.
- Provider probe never submits a prompt or observation payload and does not return the API key.
- Backup verification detects modified files; restore validates before replacement, preserves a rollback copy and migrates supported schemas.

## Known limitations / MVP blockers

- No physical sensor protocol driver or calibration-backed sensor verification.
- No model/firmware-specific UGV/AMR driver or real robot task execution.
- No cryptographically authenticated third-party agent identity, A2A federation or MCP execution.
- No production user authentication, role-based access control, remote deployment hardening or distributed scheduler.
- Software Dispatch Inhibit is not a physical E-stop, Safety PLC or hardware interlock.
- No field pilot or agronomic validation with an operator/supervisor team.
- Backup is manual and local, not encrypted or remotely replicated.

**Release policy:** stay in 0.9.x. Do not declare v1.0 or MVP completion until the real-device vertical slice in `docs/operations/MVP_ACCEPTANCE_MATRIX_AR.md` has passed.
