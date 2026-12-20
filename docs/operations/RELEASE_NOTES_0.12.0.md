# FarmWeave v0.12.0 — Agent Studio Conversation

## Summary

v0.12.0 adds a persistent multimodal conversation workspace to Agent Studio. It is a new interaction path alongside (not a replacement for) the persisted ten-step multi-agent Run Team workflow.

## What changed

- Persistent chat conversations, messages and uploaded-attachment metadata in SQLite schema v12.
- Nine specialist role profiles selectable per conversation.
- Text chat with provider/model/status labels and history.
- Image selection, camera capture on supported devices, clipboard paste, drag/drop and inline previews.
- Audio recording through MediaRecorder, audio playback and bounded 15 MB recording size.
- Browser SpeechRecognition dictation when available. Browser vendors may process dictation audio; this is not guaranteed to remain local.
- Optional server-side audio transcription, explicitly requested by the operator, through an OpenAI-compatible `/audio/transcriptions` endpoint. The transcription model is configurable with `OPENAI_TRANSCRIPTION_MODEL`.
- Browser text-to-speech for assistant messages.
- OpenAI-compatible data-URL image payloads and native Ollama image payloads.
- Account-scoped conversation/media access, signature-based content detection, random stored names, SHA-256/length integrity checks, bounded payload sizes and authenticated non-static media routes.
- Pending unsent uploads purged after 24 hours; conversation deletion removes associated file bytes. Guest/demo history and files are purged on guest logout.

## Upgrade

1. Stop the old FarmWeave process.
2. Back up `data/farmweave.sqlite3` and the `data` directory.
3. Extract the release into a new folder.
4. Move the existing `data` directory into the new folder (or retain the configured `FARMW_DATA_DIR`).
5. Start with `start_windows.bat` or `python run.py`. Schema v12 migrates automatically from v11 and earlier supported schemas.
6. Hard-refresh the browser with Ctrl+F5.

## Provider configuration

The default `FARMW_MODEL_PROVIDER=mock` is a deterministic local fallback and does not provide generative responses, image understanding or audio transcription.

For compatible hosted/local gateways, configure these server-side in `.env`:

```dotenv
FARMW_MODEL_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=replace-on-server
OPENAI_MODEL=your-vision-capable-chat-model
OPENAI_TRANSCRIPTION_MODEL=whisper-1
```

The chat model must support image input. The provider must implement compatible `/chat/completions` and, for server transcription, `/audio/transcriptions` endpoints. Compatibility is provider-specific and must be verified. Do not expose API keys in browser code or commit `.env`.

Ollama supports image chat through its native `/api/chat` request format when the selected model has vision capability. The bundled Ollama adapter does not implement server-side audio transcription; browser dictation or a configured compatible transcription endpoint is needed.

## Privacy and security

Attachments are stored in `data/agent-chat/attachments/`, are not encrypted at rest, and are not served from static paths. They are delivered through authenticated owner-scoped API routes. File type is detected from bytes and integrity is checked before use. Images are sent to the configured model only when the message is sent; audio is sent for server transcription only after explicit operator action. Browser dictation may use the browser vendor's speech service. Guest mode never forwards images or audio to remote providers.

FarmWeave is still intended for trusted local operation. Restrict OS access to `data`, protect backups, and do not expose the server to the public internet without a separately reviewed authentication, TLS, tenant-isolation and data-protection design.

## Explicit limits

- Chat role profiles are prompts/personas routed through the configured model provider; they are not nine independently running autonomous processes.
- The chat has no tool broker, mission approval, robot dispatch or device-control authority.
- Run Team remains the separate persisted ten-step multi-agent workflow.
- No live provider request, microphone, camera or physical device was exercised in automated tests. Provider payload compatibility is tested with mocked HTTP responses.
- The default Mock provider cannot understand image pixels or transcribe audio.
