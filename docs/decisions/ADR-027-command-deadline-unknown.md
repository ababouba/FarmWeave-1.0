# ADR-027 — Expired In-flight Commands Become UNKNOWN

- **Status:** Accepted for v0.7.0
- **Date:** 2026-12-16

## Context

An in-flight command can stop producing events because of network interruption, adapter failure, process restart or loss of telemetry. Expiry cannot prove the device did not execute the command.

## Decision

A manual deadline sweep checks `REQUESTED`, `ACKNOWLEDGED` and `RUNNING` commands. Invalid or expired deadlines are moved to `UNKNOWN`; task and mission state are updated conservatively and an audit event is written. The sweep never retries. Startup recovery uses the same UNKNOWN principle for in-flight commands.

## Consequences

Operators must reconcile ambiguous outcomes. The current UI does not offer an automatic retry, and the monitor is manually triggered rather than scheduled.
