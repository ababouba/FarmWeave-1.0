# ADR-018 — Strict JSON parsing and canonical sensor-ingress identity

**Status:** Accepted for version 0.2.0  
**Date:** 16 December 2026

## Context

The local sensor-ingress endpoint accepts messages from future protocol-specific bridges. Python's default JSON decoder accepts non-standard numeric constants such as `NaN` and `Infinity`, and duplicate object keys can be silently overwritten. In addition, hashing raw serialized dictionaries can make semantically equivalent JSON payloads conflict when object keys are reordered.

## Decision

- Decode UTF-8 JSON with a strict parser that rejects non-standard numeric constants and duplicate keys at every object level.
- Reject non-finite values in nested source-provided `provenance` and `location` objects before persistence.
- Compute an idempotency fingerprint from canonical JSON with recursively sorted object keys, compact separators, UTF-8 and `allow_nan=False`.
- Keep the idempotency key `(source_id, external_event_id)` and continue rejecting changed content under an already used key with HTTP 409.
- Keep source authenticity and physical measurement quality explicitly unverified; strict JSON syntax does not elevate `EXTERNAL_REPORTED` evidence.

## Consequences

A retry that only changes JSON object-key order is treated as the same event. Malformed or ambiguous JSON fails with HTTP 400 rather than being silently normalized. The endpoint still does not authenticate the sender or verify physical source identity, units or calibration.

## Verification

Tests cover duplicate keys, non-standard numeric constants, non-finite metadata, key-order-independent replay and changed-content conflict behavior.
