# GitHub preparation verification — FarmWeave v0.17.2a1

This record covers the FarmWeave-only source repository prepared from the `FarmWeave_NEXUS_Engineering_Pack_v0.17.2a1_NEXUS0.1.5` baseline. The FarmWeave directory inside that archive was compared file-by-file with the standalone `FarmWeave_v0.17.2a1.zip`; the file sets and SHA-256 hashes matched exactly.

## Repository preparation

- Repository content is FarmWeave only; no separate companion application source, package manifest, runtime, database or launcher is included.
- FarmWeave's optional external advisory connector remains because it is part of the selected FarmWeave baseline. Its external service implementation is not distributed here and it remains disabled by default.
- Reference-only raster/style material with no redistribution terms supplied in the source package was excluded. The app's SVG marks remain included.
- `.env`, API credentials, encrypted credential vaults, SQLite runtime databases, private uploads, backups and generated Python caches are excluded.
- `pyproject.toml` declares `Apache-2.0`; the full license text and NOTICE are included.
- `PACKAGE_MANIFEST.sha256` covers all repository files except itself.

## Checks completed in the preparation environment

| Check | Result |
|---|---|
| Python standard-library unittest discovery | 353 tests passed |
| JavaScript frontend smoke tests | 80/80 passed |
| Python compileall | PASS |
| Isolated local demo HTTP verification | PASS |
| First Supervisor/RBAC HTTP verification | PASS |
| `python run.py --doctor` | PASS on Python 3.13.5 / Linux |
| Repository manifest verification | PASS |
| Secret/local-data scan | No live secret or runtime database found |

The release test report for the baseline separately records 361 Python tests plus 89 subtests and 80 frontend smoke tests. A full `pytest -q` run during this packaging pass exceeded the execution time limit before completion; it is not reported as a pass here. The completed `unittest` run above is the reproducible result from this packaging pass.

## Not verified

- No real provider key or external inference request was used.
- No Windows GUI/Chromium click-through was performed in this environment.
- No physical robot, sensor, field operation, safety PLC or emergency-stop test was performed.
- No remote deployment or public-network security assessment was performed.

A green local test suite does not establish field readiness, provider uptime or production security.
