# ADR-016 — Browser launch behavior and static resource URLs

**Status:** Accepted for version 0.1.1  
**Date:** 16 December 2026

## Context

The initial HTML document used root-absolute resource references such as `/css/styles.css` and `/assets/brand/farmweave-mark.svg`. When the document was opened directly from Windows Explorer, the browser used a `file://` URL and resolved these paths against the filesystem root. This left the page unstyled and the logo unavailable. The ES-module entry point and API also require an HTTP origin and cannot provide the complete application from a directly opened HTML file.

## Decision

- Use document-relative URLs for CSS, the launch guard, and brand resources. This keeps local visual resources resolvable in both the supported HTTP deployment and a direct-file launch.
- Load the application ES module only when the page is served over HTTP or HTTPS.
- When opened through `file://`, display a styled launch guide explaining that the Python server must be started from the project root.
- Keep the Python WSGI application as the only supported full runtime; do not add a browser-only persistence mode that would diverge from the SQLite-backed service.
- On Windows, validate Python 3.10+, start the local server, poll `/api/health`, and open the browser only after readiness.
- Report an occupied port clearly instead of exposing an unhandled socket traceback.

## Consequences

The direct-file mistake is now recoverable and clearly explained, but it does not run the full application. Users must start `start_windows.bat` from the extracted project root. Automated tests verify resource delivery and relative URL declarations. This build environment blocks Chromium navigation with `ERR_BLOCKED_BY_ADMINISTRATOR`, so final visual acceptance remains a target-machine check.
