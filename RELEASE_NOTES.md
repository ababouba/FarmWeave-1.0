# FarmWeave v0.17.2a1 — Release notes

**Release status:** Experimental engineering pre-release  
**Database schema:** SQLite migration 17  
**Scope:** Real inference activation, Agent Studio route binding and a separately controlled multi-agent model runtime switch.

## Highlights

- Added a Supervisor-controlled model activation action. It sends one small synthetic prompt without farm, mission, sensor or attachment data and requires a non-empty response before activating the `default` and `chat` routes.
- Agent Studio reads the `chat` route explicitly; a saved credential or successful model metadata lookup is not treated as proof of inference.
- Added a persistent runtime setting for model-backed multi-agent calls. It remains disabled unless the Supervisor explicitly enables it.
- Preserved specialist-specific provider/model overrides; an explicit override is not silently replaced by the shared Agents route.
- Bound activation proof to the selected provider/model. Credential changes or manual changes to the active routes invalidate the proof and require a fresh synthetic inference test.
- Added authorization and DEMO-mode restrictions around provider activation and runtime settings.
- Clarified the difference between model metadata discovery, connectivity probes, model inference and actual route activation.

## Verification snapshot

The release report records 361 Python tests, 89 Python subtests and 80 JavaScript frontend smoke tests passing. Python compilation and the isolated local simulator verification also passed. These are local code tests; no live provider key or billable provider call was used by the release test suite.

## Known limits

- A successful synthetic inference proves only that the selected model returned non-empty text at that moment. It does not establish response quality, agronomic validity or continued provider availability.
- Model-backed multi-agent review is a separate opt-in setting; enabling chat alone does not enable it.
- Specialist overrides remain independent of the shared Agents route.
- No physical robot/sensor deployment or field validation is included.
- This pre-release is loopback-only and is not a production deployment profile.

For full details see `docs/operations/RELEASE_NOTES_v0.17.2a1_AR.md` and `docs/operations/TEST_REPORT_v0.17.2a1_AR.md`.
