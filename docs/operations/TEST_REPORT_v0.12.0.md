# FarmWeave v0.12.0 — Test Report

## Automated suite

- Python: 246 passed.
- Python subtests: 36 passed.
- JavaScript frontend smoke tests: 58 passed.
- Python bytecode compilation: passed.
- JavaScript syntax checks for all `web/js/*.js`: passed.

## Chat coverage

- SQLite v12 migration and chat table creation.
- Persistent conversations and profile switching.
- Owner scoping for conversations and attachments.
- File signature validation and path-safe storage.
- SHA-256/byte-count integrity check before content delivery and model forwarding.
- Combined image payload limits and rollback before provider invocation.
- Image forwarding only after explicit message send.
- Explicit audio transcription, cached transcription and appending transcript to a later user message.
- No inference from untranscribed audio; DEMO blocks external model and transcription requests.
- Provider failure persistence and safe advisory status.
- Attachment and conversation deletion, owner-data cleanup and pending attachment cleanup.
- HTTP upload/read/send/delete flow and no static attachment exposure.
- OpenAI-compatible image data URL payload contract, multipart transcription request, configurable transcription model and Ollama native image format. These provider tests use mocked HTTP responses only.
- Agent Studio composer, profile selector, camera/audio controls, translation strings and responsive CSS.

## Not tested / not claimed

- No live OpenAI-compatible endpoint or live Ollama server was called.
- No real microphone, browser dictation service, camera or speaker was physically exercised.
- No browser automation through Chromium was run for the final visual appearance.
- No physical sensor, robot or agricultural field integration was tested.
- Attachments are not encrypted at rest. This is still a trusted-local-use release.

## Reproduction

From the repository root:

```bash
python -m pytest -q
node --test tests/frontend-smoke.mjs
for f in web/js/*.js; do node --check "$f"; done
python -m compileall -q app tests
```
