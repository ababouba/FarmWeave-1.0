# Test Report — FarmWeave v0.11.1

## Scope

This patch release fixes sidebar navigation to Agent Studio and other navigation groups. It does not change the agent DAG, database schema, adapter contracts or dispatch authority.

## Results

- Python: **221 passed**, plus **36 subtests passed**.
- JavaScript frontend: **55 passed**, **0 failed**.
- Static resource test: confirms `web/js/navigation.js` is served by the same-origin WSGI application.
- Navigation helper behavior: confirms click delegation reaches the `agents` item outside the first nav group; rejects matching elements outside the sidebar; supports cleanup; keeps the active CSS class and `aria-current` synchronized.
- Agent Studio rendering regression: existing tests still verify all ten role cards, wave/group content, run history, event journal and NEXUS advisory boundary.

## Browser limitation

A Chromium click-through run was attempted against an isolated local FarmWeave server. The browser process in this validation environment returned `net::ERR_BLOCKED_BY_ADMINISTRATOR` when navigating to loopback HTTP URLs. Therefore, a real Chromium visual click-through is **not claimed as passed**. The user should verify the extracted release locally by clicking Agent Studio or opening `http://127.0.0.1:8765/#/agents`.

## Database and safety

- No database schema migration. Existing SQLite databases are preserved.
- No agent execution/tool permissions changed.
- Agent Studio remains an operator-facing view; the multi-agent runtime remains advisory and human-governed.
