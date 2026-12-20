# Release Notes — FarmWeave v0.17.1a1

**Date:** 18 December 2026  
**Release type:** Pre-release engineering increment

## Provider integration

- Added OpenRouter and `nvidia/nemotron-3-ultra-550b-a55b:free` to FarmWeave’s provider configuration sample. The safe offline startup defaults remain `FARMW_MODEL_PROVIDER=mock` and `FARMW_AGENT_LLM_ENABLED=0`; a Supervisor must deliberately select OpenRouter and enable model calls after a credential test. NEXUS separately seeds OpenRouter/Nemotron as its default.
- For this exact OpenRouter model, FarmWeave adds `reasoning: {"enabled": true}`, omits the unsupported `response_format` parameter, and uses a JSON-only prompt instruction when a structured response is requested.
- FarmWeave captures the returned opaque `reasoning_details`, stores it in private assistant metadata, and sends it back unchanged on the corresponding follow-up turn. It is not exposed as ordinary user-visible message text.
- Preserved all 22 FarmWeave provider entries and the 17 OpenAI Chat Completions-compatible provider adapters in NEXUS. FarmWeave retains native Anthropic Messages, Gemini GenerateContent, OpenAI Responses, Ollama and local Mock paths.
- Separated Mistral's OpenAI-compatible chat endpoint from its native model-catalogue endpoint. xAI and Perplexity model listing are marked unsupported in these adapters, with manual model ID entry retained.
- Corrected Novita's Chat Completions base path and aligned the relevant provider URL references.
- Added capability-aware provider UI rendering and provider compatibility matrices for both projects.

## NEXUS changes in the companion package

- NEXUS `0.1.3` has an Arabic RTL operator console styled with FarmWeave's charcoal/olive/gold visual language.
- Provider selection now drives the API-key pool, Chat Completions URL, model enumeration and live inference test.
- Added optional base URL environment overrides, with HTTPS required for remote URLs and HTTP accepted only for loopback endpoints. URL credentials, query strings and fragments are rejected.
- Updated diagnostics so a live test is performed against the selected provider rather than assuming Groq.
- The root Windows launcher starts the two independent local servers. NEXUS opens its own server console after its database and startup checks; an additional script is provided for a local production build.

## تحذير خصوصية

توضح لقطة صفحة OpenRouter التي زوّدنا بها المستخدم أن بيانات جلسات نقطة NVIDIA المجانية قد تُسجّل لتحسين منتجات وخدمات NVIDIA. استخدم بيانات اصطناعية أو منزوعة الهوية أثناء التقييم؛ لا ترسل بيانات المزرعة السرية أو البيانات الشخصية قبل مراجعة شروط الحساب ومعالجة البيانات واعتمادها.

## Verification boundaries

- No provider API key was supplied; no real generation call, quota, free-tier availability, account model entitlement, or provider uptime was verified.
- Windows batch files were inspected but not executed on Windows.
- FarmWeave has no physical robot/sensor field integration or agronomic field validation.
- NEXUS dependency installation, TypeScript project typecheck, lint and Next.js production build remain unverified because dependencies were not installed in this environment.
- FarmWeave's license remains unresolved; do not publish it under Apache-2.0 based on NEXUS's separate license.
