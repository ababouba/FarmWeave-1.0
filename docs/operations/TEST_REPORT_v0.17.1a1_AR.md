# Test Report — FarmWeave v0.17.1a1 and NEXUS 0.1.3

**Date:** 18 December 2026  
**Scope:** FarmWeave provider catalogue and OpenRouter contract, UI capability flags, NEXUS provider routing and launch packaging.

## FarmWeave checks

| Check | Result |
|---|---:|
| Python test files | 32/32 executed |
| Python unittest cases | **340 passed, 0 failed** |
| Frontend smoke tests | **75 passed, 0 failed** |
| Python compileall | PASS |
| Mission-gate synthetic benchmark | PASS |
| Local demo end-to-end verifier | PASS |

The 340 Python tests were executed in three independent batches to keep execution within the test environment's time limit. Some maintenance-worker tests intentionally log exceptions to verify recovery; those tests passed.

The 25-case mission-gate benchmark produced:

- 21 blocked/invalid synthetic cases.
- Single-path reference and multi-agent pipeline matched all 25 encoded decisions.
- 0 multi-agent false accepts in blocked cases.
- 0 decision mismatches against the encoded deterministic reference.
- 0 actuation-authority violations and 0 human-approval boundary violations.
- Intent-only proposal generator emitted 9 triggers on blocked cases; it is not a policy engine and must not be used as one.

This benchmark represents one simulator workflow (`soil_moisture → inspect_zone`) with 25 contract fixtures; it is not 25 different agronomic scenarios and does not establish field accuracy or superiority of Multi-Agent.

## NEXUS checks

| Check | Result |
|---|---:|
| Node built-in unit tests | **25 passed, 0 failed** |
| Provider registry coverage | 17 Chat Completions-compatible providers present |
| OpenRouter default model / URL contract | PASS |
| `reasoning_details` pass-through tests | PASS |
| Provider base URL override tests | PASS |
| HTTPS / loopback / embedded credentials / query string validation | PASS |

## What was not completed

- No API key was supplied. No live OpenRouter, Groq, OpenAI, DeepSeek, Qwen, Mistral, Together, Fireworks, Cerebras, xAI, SambaNova, NVIDIA NIM, Perplexity, Novita, DeepInfra, Hugging Face or Nebius inference call was sent.
- No provider's key validity, account balance, free-tier quota, model entitlement, streaming behavior, live availability or latency is certified by these local tests.
- NEXUS dependencies were not present. A global `tsc --noEmit` invocation could not serve as a project typecheck because Next.js, React, Drizzle and Node type packages were unresolved. `npm run typecheck`, `npm run lint` and `npm run build` therefore remain unverified.
- NEXUS was not started against a live PostgreSQL service; Windows scripts were not executed on Windows.
- No Chromium-driven browser session or physical FarmWeave robot/sensor was used.

## Result

**FarmWeave:** local pre-release verified by automated unit/UI/demo tests.  
**NEXUS:** provider routing and isolated Node tests verified; full Next.js application build and database runtime are pending dependency-backed verification.  
**Neither project is certified production-ready or field-validated.**
