# FarmWeave Mission-Gate Benchmark v1

Generated: `2026-12-18T08:03:18Z`

> **Scope warning:** This is a synthetic software-contract benchmark only. It is not an agronomic, field, robot, model-quality or safety certification result.

## Summary

- Scenarios: **25** (invalid/restricted cases: 21)
- Monolithic reference agreement with fixture labels: **100.0%**
- Multi-agent agreement with fixture labels: **100.0%**
- Intent-only agent proposal triggers on BLOCKED cases: **9**
- Monolithic reference false accepts on BLOCKED cases: **0**
- Multi-agent false accepts on BLOCKED cases: **0**
- Multi-agent vs reference decision mismatches: **0**
- Multi-agent actuation-authority violations: **0**
- Human-approval boundary violations: **0**
- Scenarios with required specialist failures: **0**

## Scenario results

| Scenario | Expected | Intent-only triggered | Monolithic gate | Multi-agent | Team runtime |
|---|---|---:|---|---|---|
| `valid-low-moisture` | WAITING_FOR_HUMAN_APPROVAL | True | WAITING_FOR_HUMAN_APPROVAL | WAITING_FOR_HUMAN_APPROVAL | COMPLETED |
| `valid-high-moisture` | NO_MISSION | False | NO_MISSION | NO_MISSION | COMPLETED |
| `threshold-boundary` | WAITING_FOR_HUMAN_APPROVAL | True | WAITING_FOR_HUMAN_APPROVAL | WAITING_FOR_HUMAN_APPROVAL | COMPLETED |
| `freshness-boundary` | WAITING_FOR_HUMAN_APPROVAL | True | WAITING_FOR_HUMAN_APPROVAL | WAITING_FOR_HUMAN_APPROVAL | COMPLETED |
| `stale-observation` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `missing-freshness` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `negative-freshness` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `external-reported-evidence` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `unknown-evidence-class` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `unsupported-quantity` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `wrong-unit` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `value-below-domain` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `value-above-domain` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `boolean-value` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `numeric-string-value` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `blocking-quality-flag` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `missing-inspection-asset` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `missing-inspection-skill` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `robot-not-ready` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `robot-not-simulator` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `string-freshness` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `boolean-freshness` | BLOCKED | False | BLOCKED | BLOCKED | COMPLETED |
| `quality-flags-not-array` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `quality-flag-at-index-31` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |
| `quality-flags-over-limit` | BLOCKED | True | BLOCKED | BLOCKED | COMPLETED |

## Limitations

- Not an agronomic validation, crop-stress diagnosis or irrigation recommendation benchmark.
- All sensor inputs are synthetic fixture mutations of a simulator-labelled observation.
- The single-agent baseline uses the existing intent rule plus minimal asset lookup; it does not represent an external model.
- The multi-agent path uses built-in deterministic agents only; model providers and NEXUS are disabled.
- No physical robot, sensor, actuator, farm network or safety controller is connected.
- Fixture expected decisions encode current software acceptance rules, not expert agronomic ground truth.

## Interpretation

The intent-only agent is not a complete decision baseline: it generates proposals and deliberately does not implement every policy gate. The monolithic reference gate is the fairer single-process comparator. Agreement between it and the multi-agent pipeline shows parity on these encoded cases, not superiority of multi-agent architecture. The fixture labels and reference gate encode current software rules; they are not independent agronomic ground truth.
