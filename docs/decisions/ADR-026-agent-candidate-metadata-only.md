# ADR-026 — External Agent Candidates Are Metadata Only

- **Status:** Accepted for v0.7.0
- **Date:** 2026-12-16

## Context

FarmWeave is intended to support first-party and external agents, but the current application has no complete remote identity, authenticated transport, manifest verification, permission broker or remote tool execution layer.

## Decision

Add a persistent metadata-only candidate registry. Reject endpoint and secret fields. Fix trust, authority and execution flags to unverified/advisory/disconnected/disabled at registration time. Keep external candidates out of the runtime and never dynamically import code.

## Consequences

The UI can inventory prospective agents and their claimed capabilities/permission needs without implying they are connected or trusted. A later transport implementation must be a separate reviewed milestone.
