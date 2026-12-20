# Dependencies and third-party services

## Python runtime

The application backend in this baseline uses the Python standard library. `pyproject.toml` declares no mandatory third-party runtime dependencies.

## Optional Python packages

- `cryptography>=42.0` — optional on non-Windows platforms for AES-GCM provider-credential vault encryption. Windows uses the current user's DPAPI implementation.
- `pytest>=8.0` — optional test/developer convenience. The committed test suite is based on `unittest` and can be run with the Python standard library.

Install the optional secure-vault dependency with:

```bash
python -m pip install 'cryptography>=42.0'
```

If you prefer to run the suite through pytest instead of the standard-library `unittest` runner, install `pytest>=8.0`.

## Browser and test tooling

- The application frontend uses browser-native HTML, CSS and JavaScript; no npm runtime bundle is required for FarmWeave.
- `tests/frontend-smoke.mjs` uses Node.js's built-in test runner and has no npm dependencies.

## External providers and services

Model providers, speech/transcription endpoints and the optional external advisory-agent service are not bundled. They may require separate accounts, API keys, billing, regional availability and acceptance of provider-specific data-processing terms.

## License boundary

This repository's Apache-2.0 license applies to the original FarmWeave project material for which the project has distribution rights. It does not relicense Python, browser, operating-system, provider SDK, model, data, map, imagery or external-service components that users may connect separately. Check each dependency's own license and terms before redistributing a modified build.
