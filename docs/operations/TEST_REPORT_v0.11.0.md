# FarmWeave v0.11.0 — Test report

**Test scope:** FarmWeave v0.11.0 working tree, after Agent Studio, NEXUS advisory client and ten-step DAG changes.

## Automated results

| Test group | Result |
|---|---:|
| Python full suite | 221 passed |
| Python subtests | 35 passed |
| JavaScript frontend smoke suite | 52 passed |
| Python compileall | PASS |
| JavaScript syntax checks (`api`, `i18n`, `views`, `main`) | PASS |
| Local HTTP demo verification | PASS |

The local demo test starts a separate FarmWeave process with a temporary SQLite database and verifies first-run access, guest-mode restrictions, observation creation, completion and persistence of the ten-step orchestration, human approval, simulator dispatch, asynchronous `RUNNING → COMPLETED` events, rejection of external robot heartbeat for a guest, and logout revocation.

## NEXUS bridge coverage

The bridge tests use a local HTTP stub. They verify that FarmWeave sends `profile=advisory`, polls the returned run ID, rejects non-allowlisted remote hosts and embedded URL credentials, sends only a bounded observation/asset/specialist packet, rejects unexpected output fields and invalid confidence, and rejects unsafe run IDs before polling, and checks the NEXUS service/database health endpoint without invoking a model.

The health probe requires a successful `/api/health` response with `database=up`; it does not invoke a model. Its UI action is visible only to SUPERVISOR; authenticated API tests reject OPERATOR and DEMO. The probe result is held in FarmWeave process memory and resets on restart. This is contract verification, not a live integration test against NEXUS. No NEXUS model provider was contacted.

## Browser verification limitation

Playwright attempted a real Chromium click-through against the local demo server, but Chromium returned `ERR_BLOCKED_BY_ADMINISTRATOR` when navigating to loopback. Consequently, there is no visual browser-pass claim in this report. UI structure, content and three-language strings are covered by JavaScript smoke tests, not by an end-to-end rendered-browser screenshot.

## Security and physical boundary

No physical sensor or robot was contacted. Model reviewers remained disabled in the isolated local demo. NEXUS remained disabled in the local demo. All mission commands were sent only to the local simulator after a human approval step.
