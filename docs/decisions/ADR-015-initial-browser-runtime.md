# ADR-015 — Initial browser runtime and implementation stack

**Status:** Accepted for version 0.1.0  
**Date:** 16 December 2026

## Context

The Master Software Engineering & Implementation Prompt fixes the initial frontend as HTML5, CSS3 and Vanilla JavaScript, the local backend as Python Standard Library WSGI, and the initial database as SQLite. This supersedes earlier provisional React/FastAPI/PostgreSQL suggestions in the exploratory GitHub Build Plan for this first increment.

## Decision

- Serve the operator console and JSON API from one same-origin Python WSGI process.
- Use Vanilla JavaScript ES modules; no frontend framework, bundler or Node.js runtime is required to run the application.
- Use SQLite with foreign keys, WAL, explicit transactions and `PRAGMA user_version` schema versioning.
- Bind to `127.0.0.1` by default and refuse non-loopback binding unless explicitly overridden.
- Keep model-provider credentials in server environment variables.

## Consequences

This reduces initial runtime dependencies and makes the first build easy to run on Windows and Linux. It is a local development/demo runtime, not a production deployment profile. Authentication, TLS, role management, backup automation, hardened edge deployment and multi-user concurrency must be designed and tested before network exposure.

## Revisit when

- Multiple operators require authenticated concurrent sessions;
- API/schema validation or asynchronous workloads outgrow the standard-library service;
- deployment topology requires PostgreSQL/PostGIS or an event broker;
- a real device integration requires a dedicated process boundary or ROS 2 runtime.
