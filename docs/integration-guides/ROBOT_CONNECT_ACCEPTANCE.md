# Robot Connect — adapter registry and acceptance workflow (0.3.0)

This guide documents the **metadata and review workflow** currently implemented by FarmWeave. It does not describe a live robot driver. No adapter code is dynamically loaded, no protocol connection is opened by this registry and no physical command is enabled.

## 1. Supported protocol-family labels

When registering an adapter candidate, the UI/API accepts the following labels:

- `ROS2`
- `MAVLINK`
- `VDA5050`
- `ISOBUS`
- `OEM_API`
- `OPC_UA`
- `MODBUS`
- `CAN`
- `SERIAL`
- `MQTT`
- `CUSTOM`

These are categories for tracking an external adapter candidate. `SIMULATOR` is reserved for the built-in reference simulator and cannot be registered as an external physical adapter. These labels do **not** indicate that the protocol stack, driver, client SDK, device profile, vendor permission or command semantics are present in FarmWeave.

## 2. UI workflow

1. Open **Robot Connect**.
2. Register an adapter candidate with a descriptive name, protocol family, semantic version, vendor/support claim, documentation reference and declared capabilities.
3. Confirm it appears as `REGISTERED_UNVERIFIED` / `EXTERNAL_CANDIDATE`.
4. Link it to a registered robot or automation asset.
5. Confirm the resulting integration starts in `MANUAL_ONLY` with `control_scope=NO_WRITE`.
6. Assess each of the ten acceptance checks and attach an evidence class, reference and notes.
7. When all checks pass, the integration moves to `READY_FOR_REVIEW`.
8. A local operator can approve or reject the record with a reason. Approval results in `OPERATOR_REVIEWED`, but `control_scope` remains `NO_WRITE`.

The built-in reference simulator is `SIMULATOR_ONLY`; its checks do not apply as physical evidence and it cannot be approved as a physical integration. `SIMULATOR` is not accepted as an external candidate protocol family.

## 3. REST endpoints

All endpoints are served from the local FarmWeave origin, normally `http://127.0.0.1:8765`.

### List adapters, integrations, eligible assets and acceptance checks

```http
GET /api/robot-connect
```

### Register an adapter candidate

```http
POST /api/robot-connect/adapters
Content-Type: application/json
```

Example:

```json
{
  "name": "Example ROS 2 bridge candidate",
  "protocol_family": "ROS2",
  "adapter_version": "0.1.0",
  "vendor": "Example integrator",
  "support_status": "UNASSESSED",
  "documentation_ref": "local-doc:robot-interface-review-001",
  "declared_capabilities": ["inspect_zone", "report_health"]
}
```

The result is `EXTERNAL_CANDIDATE` and `REGISTERED_UNVERIFIED`. `documentation_ref` is stored as plain text and is never fetched or executed.

### Create an asset-to-adapter integration record

First register the asset under Assets & devices with an asset type such as `ground_robot`, `uav`, `tractor`, `robotic_arm` or `fixed_automation`.

```http
POST /api/robot-connect/integrations
Content-Type: application/json
```

```json
{
  "asset_id": "ASSET-ID-FROM-FARMWEAVE",
  "adapter_id": "ADAPTER-ID-FROM-REGISTRY",
  "notes": "Candidate mapping only; native interface not connected."
}
```

The default permissions are `read_access=NONE`, `task_interface=NONE`, `control_scope=NO_WRITE`.

### Update acceptance checks

```http
POST /api/robot-connect/integrations/{integration_id}/checks
Content-Type: application/json
```

Example containing one assessed item:

```json
{
  "checks": [
    {
      "check_key": "identity_firmware_confirmed",
      "status": "PASS",
      "evidence_class": "DOCUMENTARY",
      "evidence_ref": "document:manufacturer-nameplate-and-firmware-record",
      "notes": "Model and firmware recorded against the asset."
    }
  ]
}
```

Allowed check statuses are `NOT_ASSESSED`, `PASS` and `FAIL`. Every `PASS` requires a non-empty evidence reference and an evidence class other than `NONE`. `SIMULATED` evidence is rejected for **every** passing physical acceptance check.

The final check key is `real_integration_test_passed`; it can pass only with `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT` or `PRODUCTION` evidence. A document or simulation alone is insufficient.

### Operator review

```http
POST /api/robot-connect/integrations/{integration_id}/review
Content-Type: application/json
```

```json
{
  "decision": "APPROVE",
  "reason": "Ten acceptance items reviewed against the cited evidence.",
  "reviewed_by": "local_operator"
}
```

The API returns `OPERATOR_REVIEWED` after all ten checks pass. That status records a local review only; it does not mean FarmWeave independently verified the evidence, certified the safety case or activated control.

## 4. Acceptance check keys

| Key | Required subject |
|---|---|
| `identity_firmware_confirmed` | Device identity, model and firmware |
| `interface_legal_access_verified` | Interface/SDK/API availability and legal access |
| `capabilities_operating_domain_documented` | Supported functions and operating domain |
| `read_write_permissions_established` | Exact read/write and control permissions |
| `data_semantics_documented` | Schemas, units, coordinate frames and time semantics |
| `adapter_conformance_tests_passed` | Versioned adapter contract/conformance tests |
| `authentication_secrets_handled` | Authentication, authorization and secrets handling |
| `failure_recovery_tested` | Timeout, disconnection, stale-data and recovery behavior |
| `safety_boundary_defined` | Local safety boundary and human handover |
| `real_integration_test_passed` | Vendor sandbox, hardware-in-loop or physically bounded test |

Evidence class is validated against each check subject:

| Check key | Evidence classes accepted for PASS |
|---|---|
| `identity_firmware_confirmed` | `DOCUMENTARY`, `CONFORMANCE_TEST` |
| `interface_legal_access_verified` | `DOCUMENTARY` |
| `capabilities_operating_domain_documented` | `DOCUMENTARY`, `CONFORMANCE_TEST` |
| `read_write_permissions_established` | `DOCUMENTARY`, `SECURITY_TEST` |
| `data_semantics_documented` | `DOCUMENTARY`, `CONFORMANCE_TEST` |
| `adapter_conformance_tests_passed` | `CONFORMANCE_TEST`, `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP` |
| `authentication_secrets_handled` | `SECURITY_TEST` |
| `failure_recovery_tested` | `FAULT_TEST`, `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP` |
| `safety_boundary_defined` | `SAFETY_REVIEW` |
| `real_integration_test_passed` | `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT`, `PRODUCTION` |

A reference string is not cryptographic attestation and is not independently validated by this build.

## 5. Evidence class values

`NONE`, `DOCUMENTARY`, `CONFORMANCE_TEST`, `SECURITY_TEST`, `FAULT_TEST`, `SAFETY_REVIEW`, `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT`, `PRODUCTION`, `SIMULATED`.

`SIMULATED` may describe simulation evidence, but cannot pass a physical acceptance check. For `real_integration_test_passed`, only `VENDOR_SANDBOX`, `HARDWARE_IN_LOOP`, `FIELD_PILOT` or `PRODUCTION` may pass.

## 6. Runtime allowlist versus candidate registry

The database adapter catalogue and the executable runtime are intentionally separate. `app/gateways/robot/contracts.py` defines the typed `RobotAdapter` interface; `app/gateways/robot/registry.py` stores only adapter instances explicitly constructed by trusted application code. The registry never imports a module or loads code from an adapter row.

Only the built-in `adapter-sim-inspection-v1` reference simulator is registered in 0.3.0. Its health snapshot is `SIMULATOR_READY` with evidence `SIMULATED` and `physical_device_connected=false`. It is bound to `UGV-SIM-001` and rejects other asset IDs. Mission dispatch resolves this adapter through the runtime allowlist and verifies the target asset and skill first.

A future real adapter must implement the typed contract, be added through a deliberate code-reviewed registration change and pass model/firmware-specific tests. Health I/O must use bounded timeouts; the service calls health snapshots outside SQLite connections and maps thrown errors to `UNKNOWN`. Registering a candidate in the UI does not make it executable.

## 7. Current security and control boundary

- The registry accepts metadata, not executable adapter packages.
- No user-supplied documentation URL is fetched.
- Candidate capabilities are declarations, not active FarmWeave skills.
- An operator review does not alter the `NO_WRITE` control scope.
- The local app has no production authentication/RBAC or remote trust model.
- Keep the application loopback-only. Do not expose it to a farm OT network or the internet.
- Do not use the local acceptance record as a replacement for a device-specific risk assessment, safety validation, OEM commissioning or statutory requirements.

## 8. What is required for a real driver

A future driver increment must identify at least one exact robot/device model and firmware family, obtain its authoritative interface documentation and legal SDK/API access, define typed telemetry and task contracts, implement the protocol adapter, add simulator/contract tests and hardware-in-loop or vendor sandbox tests, handle credentials and reconnection, and define an independent safety/control authorization boundary. It must not be generalized to all products using a protocol label.
