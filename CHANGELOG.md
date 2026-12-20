# Changelog — FarmWeave v0.17.2a1 baseline

This repository is intentionally frozen at the FarmWeave `v0.17.2a1` baseline. The release-level changes are summarized below; the detailed chronological engineering record remains in `docs/operations/`.

## v0.17.2a1

- Added synthetic model inference activation before the `default` and `chat` routes are committed.
- Bound Agent Studio chat to the explicitly activated `chat` route.
- Added a separately controlled, persisted switch for model-backed multi-agent reviews.
- Preserved explicit per-role provider/model overrides and added proof invalidation when credentials or active routes change.
- Added regression coverage for successful activation, failed/empty inference, role-route inheritance, Supervisor permissions and DEMO-mode restrictions.
