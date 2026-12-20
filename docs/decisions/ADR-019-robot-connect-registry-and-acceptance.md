# ADR-019 — Robot Connect registry and physical-integration acceptance gate

**Status:** Accepted for FarmWeave 0.3.0  
**Date:** 2026-12-16  
**Scope:** Robot/automation adapter catalogue, asset-to-adapter integration records, evidence-backed review.  

## Context

FarmWeave must represent heterogeneous robots and automation assets without assuming that one transport or middleware is universal. A protocol family name (ROS 2, MAVLink, VDA 5050, ISOBUS, an OEM API, OPC UA, Modbus, CAN, serial, MQTT or custom) is not proof that a specific device model, firmware, endpoint, permission scope or operational function is supported.

The CONNECT FABRIC architecture requires a capability-based boundary: only documented and tested functions may be represented as available. Native low-level control and safety functions remain with the OEM/controller or a separately validated safety architecture. AI agents cannot bypass the application policy, operator review or device adapter.

## Decision

FarmWeave 0.3.0 implements a **data-only adapter registry** and a **ten-check physical-integration acceptance record**.

1. Registering an adapter stores metadata only: name, protocol family, version, vendor, documentation reference, declared capabilities and support claim.
2. Every externally registered adapter is `EXTERNAL_CANDIDATE` and `REGISTERED_UNVERIFIED`.
3. No uploaded code, package, driver, endpoint or documentation reference is executed, fetched or dynamically loaded.
4. Linking a candidate adapter to a robot asset creates an integration with `NO_WRITE` and no discovered read/task interface. The record remains manual/unverified until assessed.
5. The built-in reference adapter is permanently `BUILT_IN_SIMULATOR` / `SIMULATOR_ONLY`. It cannot be promoted to a physical integration, even when linked to an asset entered manually as a physical candidate.
6. An acceptance check can pass only with a non-empty evidence reference and an evidence class. `SIMULATED` evidence cannot pass any physical acceptance check.
7. The final real-integration check specifically requires one of `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT` or `PRODUCTION` evidence.
8. Evidence classes are checked against the subject of each acceptance check (for example, security, fault-recovery and safety checks require their corresponding evidence classes). The `SIMULATOR` label is reserved for the built-in simulator and is not accepted as an external physical-adapter family.
9. All ten checks must pass before an operator review can be recorded. Review produces `OPERATOR_REVIEWED`; this is a local review record, not independent certification or proof of hardware safety.
10. `control_scope` remains `NO_WRITE` after review. This feature does not create a physical command path.
11. Each registration, integration change, check update and review decision is written to the audit journal.

## Ten acceptance checks

- `identity_firmware_confirmed`
- `interface_legal_access_verified`
- `capabilities_operating_domain_documented`
- `read_write_permissions_established`
- `data_semantics_documented`
- `adapter_conformance_tests_passed`
- `authentication_secrets_handled`
- `failure_recovery_tested`
- `safety_boundary_defined`
- `real_integration_test_passed`

The checks use subject-specific evidence classes: identity (`DOCUMENTARY` or `CONFORMANCE_TEST`); legal interface access (`DOCUMENTARY`); capability/domain (`DOCUMENTARY` or `CONFORMANCE_TEST`); permissions (`DOCUMENTARY` or `SECURITY_TEST`); data semantics (`DOCUMENTARY` or `CONFORMANCE_TEST`); conformance (`CONFORMANCE_TEST`, `VENDOR_SANDBOX` or `HARDWARE_IN_LOOP`); credential/security handling (`SECURITY_TEST`); failure recovery (`FAULT_TEST`, `VENDOR_SANDBOX` or `HARDWARE_IN_LOOP`); safety boundary (`SAFETY_REVIEW`); and final integration test (`VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT` or `PRODUCTION`). A link or note is an operator-supplied evidence reference; the software does not independently validate the linked artifact or the truth of the claim.

## Lifecycle semantics

- `REGISTERED_UNVERIFIED`: candidate adapter metadata exists; no executable adapter is loaded.
- `MANUAL_ONLY`: the asset/adapter pairing has no verified interface or usable device capability.
- `IN_REVIEW`: at least one acceptance check has been assessed, but the full gate is incomplete.
- `BLOCKED`: one or more checks failed or the operator rejected the review.
- `READY_FOR_REVIEW`: all ten checks have been marked PASS under the evidence rules; operator review remains outstanding.
- `OPERATOR_REVIEWED`: a local operator recorded approval after the full gate; still no write/control path is enabled.
- `SIMULATOR_ONLY`: record belongs to the built-in reference simulator and cannot satisfy physical acceptance.

## Consequences

### Positive

- Candidate adapters can be catalogued without claiming compatibility.
- Asset-specific evidence and review decisions are stored independently.
- The integration gate is inspectable and auditable.
- Simulator records cannot be silently upgraded to physical evidence.
- The feature is usable before a specific vendor SDK/robot is selected.

### Limitations and deferred work

- No ROS 2, MAVLink, VDA 5050, ISOBUS, OEM, OPC UA, Modbus, CAN, serial or MQTT robot driver is included by this ADR.
- Declared capabilities are not verified by the registry and must not be invoked as device skills.
- Evidence references are supplied by the local operator and are not automatically fetched or checked.
- The local demo actor is not production identity or role-based approval.
- `OPERATOR_REVIEWED` is not safety certification and does not authorize physical actuation.
- A future physical adapter requires a separately scoped ADR, device-specific documentation, legal/SDK review, adapter contract tests, security review, fault tests, bounded field validation and a separate control authorization design.

## Validation

The 0.3.0 automated suite tests candidate registration, no-write defaults, simulator-only behavior, all ten gate checks, simulated-evidence rejection, non-simulated final evidence requirements, approval blocking and audit records. The suite does not test a physical robot.
