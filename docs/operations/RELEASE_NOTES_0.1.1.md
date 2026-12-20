# FarmWeave 0.1.1 — Browser launch fix

## User-reported issue

The dashboard opened as an unstyled HTML page with a broken logo. The address bar in the supplied screenshot showed a local `file:///.../web/index.html` address.

## Confirmed cause

The project was opened by double-clicking `web/index.html` instead of starting the Python WSGI server. The HTML also used root-absolute static paths (`/css/...`, `/assets/...`), which do not resolve to the project folder under the `file://` scheme. The browser module and REST API require an HTTP origin.

## Changes in 0.1.1

- Converted CSS, launch-guard and brand asset references to document-relative URLs.
- Added a local-file launch guide with English, Chinese and Arabic instructions.
- Loads the main JavaScript ES module only when served through HTTP/HTTPS.
- Enhanced the Windows launcher to validate Python 3.10+, keep the terminal visible, and explain startup errors.
- The server now waits for `/api/health` to pass before opening the browser.
- Improved port-conflict feedback.
- Added HTTP tests for every frontend module and brand asset and for the relative HTML references.

## Correct usage

Extract the archive. Open the `FarmWeave` root directory and double-click `start_windows.bat`. Do not open `web/index.html` directly. The application will open at `http://127.0.0.1:8765` after the local API is ready.

The application remains a local simulated MVP. The patch does not introduce physical robot or sensor integrations.
