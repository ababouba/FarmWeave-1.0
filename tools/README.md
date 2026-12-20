# Local support tools

Run these commands from the FarmWeave project root. They use the same `.env`, database path and data directory as the server.

- `py -3 run.py --show-setup-token`: reprints the current first-supervisor token, or rotates it if missing/expired. It does not start another server. It refuses to issue a token after an active local account exists.
- `py -3 run.py --doctor`: checks the local Python runtime, frontend files, data-directory write access, SQLite integrity/schema, local account setup state and whether the configured port is available. It does not print credentials or token values.

On Windows, `show_setup_token_windows.bat` and `check_farmweave_windows.bat` run the corresponding command and leave the result visible.


## Verify the local guest simulator path

From the project root run:

```bash
python tools/verify_local_demo.py
```

The script starts a separate `run.py` process on an ephemeral loopback port, uses a temporary SQLite database, exercises the complete guest simulator mission flow over HTTP, checks that external device heartbeat ingress is rejected for guests, signs out, and removes the temporary database. It does not use or modify the project's `data/farmweave.sqlite3` and does not contact physical devices.


## First Supervisor setup verification

Run `python tools/verify_first_supervisor_setup.py` to launch an isolated temporary FarmWeave server and verify the tokenless first-account flow, automatic Supervisor role, authenticated session, Model Gateway access, duplicate-signup rejection and loopback Host restriction. The script uses a temporary database and removes it on exit.
