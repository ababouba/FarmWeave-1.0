> **Historical note:** This release note documents the old one-time-token setup. It was superseded in FarmWeave v0.13.3. Current local setup creates the first Supervisor account directly in the browser without a token. See `docs/runbooks/FIRST_RUN_SETUP_RECOVERY_AR.md`.

# FarmWeave v0.9.3 — Release notes

## Purpose

This maintenance release closes a first-run onboarding failure mode observed during Windows setup. The initial supervisor token remains a secret and is never exposed through the browser API; a local CLI can now retrieve the active token from the same configured database or rotate it when missing/expired.

## Changes

- `py -3 run.py --show-setup-token`: prints/recover the active one-time setup token and exits without starting another server.
- The command is safe to run while the corresponding local server remains open. It uses the configured `FARMW_DB_PATH` and `FARMW_DATA_DIR`, reuses a valid token, rotates a missing/expired token, and refuses to issue one if an active local account already exists.
- `show_setup_token_windows.bat`: Windows helper for token recovery.
- The first-run UI shows the recovery command in English, Simplified Chinese and Arabic, including a targeted message when the token is rejected.
- `py -3 run.py --doctor`: local diagnostics for Python version, static web files, data-directory write access, SQLite integrity/schema, active accounts, bootstrap state and configured port.
- `check_farmweave_windows.bat`: Windows helper for diagnostics.
- Added CLI subprocess tests for valid token reuse, missing token file, expired token rotation, active-account refusal and diagnostics secrecy.
- No database schema change. SQLite schema remains v10.

## Run on Windows

```bat
start_windows.bat
```

If first-run setup shows an invalid/expired token, use a second Command Prompt in the same project folder:

```bat
py -3 run.py --show-setup-token
```

To diagnose the installation, stop the server with Ctrl+C and run:

```bat
py -3 run.py --doctor
```

## Verification

- Python suite: 162 tests passed with `ResourceWarning` promoted to errors.
- Frontend suite: 42 tests passed.
- Independent subprocess test: server startup, token recovery command while server is running, initial supervisor creation via HTTP, authenticated `/api/auth/me`, and refusal to issue a token after account creation.
- JSON/JSON Schema parse, Python compile and JavaScript syntax checks passed.
- ZIP and TAR.GZ archives were extracted independently and compared file-by-file.

## Limits

This is still a localhost-only local MVP increment. It does not add a real sensor driver, a real UGV/AMR driver, device cryptographic identity, an industrial E-stop, field validation, TLS remote deployment or production IAM. MVP acceptance remains open.
