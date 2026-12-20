# External Agent Candidate Registry — v0.7.0

## Purpose

The Agent Gateway now records candidate agent metadata separately from the one bundled deterministic proposal agent. This is a **cataloguing step only**; it is not an A2A transport, plugin loader, remote connection manager or permission grant.

## API

`POST /api/agent-connect/candidates`

Example request:

```json
{
  "name": "Field Advisory Agent",
  "provider": "Example Lab",
  "version": "1.2.0",
  "transport": "A2A",
  "documentation_ref": "https://example.org/agent-docs",
  "declared_capabilities": [
    "farmweave.read.observations",
    "farmweave.propose.missions"
  ],
  "requested_permissions": [
    "read:observations",
    "propose:missions"
  ]
}
```

The candidate appears in `GET /api/agents` and the Agent Gateway workspace.

## Enforced invariants

Every newly registered candidate is stored with:

- `lifecycle_status=REGISTERED_UNVERIFIED`
- `trust_status=UNVERIFIED`
- `authority=ADVISORY_ONLY`
- `connected=false`
- `execution_enabled=false`

The request cannot contain endpoint, URL, base URL, API key, token, secret, credentials or command-scope fields. Unknown fields are rejected. Permission requests are limited to read-only data access and proposal submission; robot execution, approval, dispatch and actuation permissions are not supported.

The allowed transport values (`A2A`, `REST_ADAPTER`, `GRPC_ADAPTER`, `SDK_ADAPTER`, `CUSTOM_ADAPTER`) are labels for a future integration pattern. They do not mean those transports are implemented.

## Trust and execution boundary

The candidate registry does not:

- resolve a remote identity;
- fetch a manifest or endpoint;
- connect to a remote process;
- issue credentials or tokens;
- load or execute packages;
- expose tools through MCP;
- permit a candidate to create authoritative mission state;
- grant command or physical-device authority.

The built-in deterministic agent is application code and remains advisory. A future agent connector requires a separate trust bootstrap, authenticated transport, schema validation, explicit read scopes, rate limits, audit events and human review. Any external agent output remains a proposal until independently validated and approved by the operator.

## Database

SQLite schema v6 adds `agent_candidates`. Existing v1-v5 application databases migrate automatically. Candidate registration is audited.
