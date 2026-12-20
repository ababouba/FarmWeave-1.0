# Test Report — FarmWeave v0.13.3

- Python: **285 passed**
- Python subtests: **80 passed**
- JavaScript: **68 passed**
- `python -m compileall -q app run.py`: PASS
- `python tools/verify_first_supervisor_setup.py`: PASS
- `python tools/verify_local_demo.py`: PASS

Coverage added for this release:

- First account is created without a token and receives the SUPERVISOR role.
- Setup session cookies are issued after first account creation.
- A second first-run signup is rejected.
- Concurrent first-run signup attempts yield exactly one successful account.
- An expired legacy token row/file is retired and does not block first account creation.
- Non-loopback Host values cannot claim the first supervisor account.
- Frontend setup form contains no token field or token recovery copy in EN/ZH-CN/AR.
- DEMO remains an explicit secondary path below the permanent account form.

All HTTP E2E scripts use temporary directories and temporary SQLite databases. No real provider keys or physical devices are used.
