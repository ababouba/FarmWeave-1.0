# GitHub Build Plan — FarmWeave Implementation Handoff

## 1. هدف الجلسة التالية

إخراج مستودع برمجي أولي قابل للتشغيل والاختبار، لا إعادة صياغة الفكرة. يبدأ البناء بعمود رأسي end-to-end صغير، لكن بعقود تسمح بالتوسع.

## 2. القرارات التقنية الأولية

هذه خيارات بداية قابلة للمراجعة عبر ADR، وليست حقائق غير قابلة للتغيير:
- Core backend: Python (FastAPI or equivalent typed service) for rapid domain/orchestration development.
- Schemas/contracts: JSON Schema + Pydantic; OpenAPI for REST; protobuf only where gRPC justifies it.
- Database: PostgreSQL; PostGIS for geometry and spatial objects; JSONB only for namespaced vendor extensions, not untyped core.
- Event transport: MQTT 5 or NATS/Redis Streams (select after local resilience and delivery semantics are tested); do not introduce several brokers initially.
- Event journal: durable append-only events in PostgreSQL or selected event store; replay tested.
- Robot integration: ROS 2 Lyrical/ros2_control when device is compatible; otherwise dedicated adapter.
- Frontend: React/TypeScript or comparable stable stack for operator console.
- Deployment: Docker Compose for first local setup; edge deployment documented.
- Tests: pytest, contract tests, adapter conformance, integration tests; hardware tests optional but reported separately.

Select exact versions after inspecting available runtime and official support. Pin dependencies and produce SBOM.

## 3. Proposed repository structure

```text
farmweave/
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── NOTICE
├── pyproject.toml
├── compose.yaml
├── .github/workflows/
├── docs/
│   ├── architecture/
│   ├── decisions/ADR/
│   ├── integration-guides/
│   ├── safety-security/
│   ├── research-evaluation/
│   └── operations/
├── contracts/
│   ├── assets/
│   ├── capabilities/
│   ├── skills/
│   ├── observations/
│   ├── agents/
│   ├── models/
│   ├── missions/
│   └── commands/
├── src/farmweave/
│   ├── domain/
│   ├── core/
│   ├── state/
│   ├── mission/
│   ├── orchestration/
│   ├── policy/
│   ├── evidence/
│   ├── edge/
│   ├── gateways/
│   │   ├── robot/
│   │   ├── sensor/
│   │   ├── agent/
│   │   └── model/
│   ├── adapters/
│   ├── domains/
│   └── api/
├── apps/
│   ├── operator-console/
│   └── worker-app/
├── examples/
│   ├── fake-sensor/
│   ├── simulated-robot/
│   ├── mock-external-agent/
│   └── missions/
├── tests/
│   ├── unit/
│   ├── contract/
│   ├── integration/
│   ├── security/
│   ├── resilience/
│   └── hardware/
├── deployment/
└── research/
    ├── baselines/
    └── evaluation/
```

## 4. First vertical slice

Scenario: sensor detects a condition requiring inspection; the system records an observation with provenance; Crop/Perception Agent produces a typed inspection proposal; orchestrator checks capabilities and availability; human approves; Robot Connect dispatches a bounded inspection task to one reference UGV or simulated test double; execution events return; human/vision verifies result; mission is closed or escalated.

Requirements:
- one real sensor driver or fully documented sensor device;
- one actual robot with a public/authorized mission interface, or a labelled simulator first;
- one operator role and one approval role;
- a mock external agent via the Agent Gateway;
- a model provider through Model Gateway, but deterministic logic still handles state transitions;
- no hazardous actuator or chemical application in first demonstrator.

## 5. Build increments

### Increment 0 — Repo governance
README, license decision, code owners, CI, dependency policy, security reporting, ADR template, reproducible environment.

### Increment 1 — Domain contracts
Asset, person, sensor, location, capability, skill, observation, mission, task, coalition, resource, proposal, decision, command, event, evidence.

### Increment 2 — Mission Core
State machine, mission graph, policy, state store, event journal, command lifecycle, audit log, unknown/reconciliation path.

### Increment 3 — Sensor Connect
One sensor; adapter; normalization; unit/time/freshness validation; sample dashboard; disconnected/stale data tests.

### Increment 4 — Robot Connect
One real or reference robot; capability manifest; skill invocation; command ID; ACK and execution states; safe stop and disconnect behavior.

### Increment 5 — Agent and Model Gateways
One built-in agent, one external mock agent, one local or commercial model API; no model direct command privileges; output schema validation.

### Increment 6 — Operator workflow
Mission review, approval/denial, manual task, pause/escalation, incident and audit view.

### Increment 7 — Resilience
Network partition, duplicate/replayed events, clock skew, device restart, adapter crash, stale capability, API outage, credentials expiry, provider replacement.

### Increment 8 — Heterogeneous pilot
Add a second modality with a physically different robot/device only after first slice passes. Compare coordination with baseline.

## 6. Definition of Done for first slice

- Fresh clone setup instructions work on supported OS.
- Automated unit, contract, API and resilience tests pass.
- Sensor observations store source, units, timestamps and quality.
- Robot adapter declares only proven skills.
- Agent and model provider can be swapped without altering mission core.
- Human approval is enforced for bounded dispatch.
- command, ACK, execution and outcome are distinct records.
- timeout yields UNKNOWN/reconcile, not blind replay.
- read-only mode works with no write permissions.
- local stack works without external cloud dependencies except optional model API.
- demo data labelled SIMULATED versus REAL.
- operational logs and audit IDs are inspectable.
- documented limitations and risks published.

## 7. Testing matrix

| Test | Expected behavior |
|---|---|
| Unknown robot protocol | register as unsupported/manual-only; no control |
| Sensor sends wrong unit | reject/quarantine or normalize only with explicit mapping |
| Stale weather reading | prevent time-sensitive mission authorization |
| External agent timeout | bounded retry/read status; no duplicated physical action |
| Model provider unavailable | route fallback or continue deterministic tasks |
| Agent returns untrusted tool request | reject unless policy permits |
| Network split | edge-safe operation and no double allocation |
| Duplicate event | idempotent state ingestion |
| Device restarts mid-task | state reconciliation and operator escalation if unknown |
| New adapter version | regression and compatibility tests required |
| Human denies action | decision recorded; no dispatch |
| Safety precondition false | dispatch blocked regardless of LLM recommendation |

## 8. Simulation and physical evidence

Simulation is for coverage and repeatability; SIL validates software integration; HIL validates real controller/interfaces; physical farm pilot validates the real environmental and human constraints. Label each dataset and result. Never present simulated robot as physical deployment.

## 9. Software licensing

Do not select a license until ownership and third-party code are audited. Apache-2.0 is a candidate for a permissive project, but check all dependencies, patents, datasets, OEM SDKs and model weights. Separate proprietary adapter plugins from open core only if legal boundaries and interfaces are clear.
