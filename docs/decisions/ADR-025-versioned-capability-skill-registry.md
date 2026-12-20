# ADR-025 — Versioned Capability and Skill Registry

- **Status:** Accepted for v0.7.0
- **Date:** 2026-12-16

## Context

Free-text skill names and protocol labels are not sufficient to prove that a runtime adapter can perform a requested task. A mission needs a versioned skill contract; a skill requires a set of capabilities; an adapter must declare those exact capabilities.

## Decision

Add code-owned, versioned capability and skill registries. Add deterministic preflight checks for trusted skill existence and `required_capabilities ⊆ adapter.capabilities`. Runtime adapters must declare capability IDs and are still loaded only from the explicit in-process allowlist.

## Consequences

- A missing capability blocks dispatch.
- Candidate metadata cannot add runtime capabilities.
- Current definitions are simulator-scoped only.
- Device discovery, physical skill execution and general planning remain future work.

## Alternatives rejected

- Treating protocol-family labels as capabilities.
- Trusting user-submitted adapter metadata as executable capability proof.
- Implicitly inferring all skills from the robot asset type.
