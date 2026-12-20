# Release Notes — FarmWeave v0.17.1a2

**Date:** 18 December 2026  
**Base:** v0.17.1a1

## Why this patch exists

The user's Windows screenshot showed a configured OpenRouter card returning `Provider metadata endpoint returned HTTP 404`. The card's visible Base URL included the operation path `/chat/completions`. FarmWeave's model discovery appends `/models` to the configured API root, so a full operation URL is not a valid base URL.

## Changes

- Added provider-aware `normalize_provider_base_url()` for OpenRouter. It removes terminal `/chat/completions`, `/responses` or `/models` suffixes while preserving the `/api/v1` root.
- Normalization occurs both when credentials are saved and when provider configuration is resolved. This repairs older encrypted-vault entries at read time without requiring credential deletion or server restart.
- The discovery routine normalizes the URL defensively before adding the metadata route. The expected URL is now exactly `https://openrouter.ai/api/v1/models`.
- Clarified the Base URL field in the English, Chinese and Arabic UI.
- Existing provider catalogue, API keys, model routes and chat adapters remain unchanged.

## Verification

- 345 Python unit/integration tests passed (`unittest discover`).
- 76 JavaScript frontend smoke tests passed.
- OpenRouter URL normalization and direct model-discovery path tests passed.
- The official OpenRouter docs specify `GET /api/v1/models`; no API key or live inference call was used in this software verification.

## Boundaries

This verifies the path construction and local contract behavior. It does not prove the user's OpenRouter key is valid, the free Nemotron model is currently available to that account, or a live request succeeds. The previously shared key must be revoked and replaced.
