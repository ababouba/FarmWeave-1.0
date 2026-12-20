# FarmWeave Core and Multi-Agent Orchestration

## 1. ما الذي نملكه في القلب؟

FarmWeave Core هو الجزء الذي ينبغي أن يبقى مستقلاً عن الروبوتات والموردين والنماذج. يملك المعاني التشغيلية الزراعية ودورة المهمات والالتزامات والحالة المشتركة وقرارات الحوكمة وسجل الأدلة.

المكونات:
- Canonical Farm Model and Identity Registry.
- Capability and Skill Registry.
- Mission Portfolio and Task Graph.
- Governed Mission Blackboard / State Store.
- Resource and Commitment Ledger.
- Policy/Validation Engine.
- Coalition/Role/Leadership Manager.
- Event Journal and Audit Trail.
- Outcome/Evidence Verification.
- Human Operational APIs and UI.
- Adapter/Agent/Model Gateways.

## 2. الوكلاء بحسب المسؤولية

### 2.1 Portfolio-level
- Farm Orchestrator: يوازن محفظة الأهداف طويلة/قصيرة الأجل.
- Mission Intake: يحول تعليمات المستخدم إلى هدف مرشح ويكشف الغموض.
- Planning/Decomposition: يشتق المهام والاعتماديات والقيود.
- Policy and Governance: يتحقق من الصلاحيات والقيود ويحدد موافقات الإنسان.

### 2.2 Domain agents
- Crop / Orchard / Greenhouse.
- Irrigation / Water / Energy.
- Dairy / Livestock / Veterinary workflow.
- Poultry / Biosecurity.
- Logistics / Storage / Cold chain.
- Maintenance / Spare parts.
- Human Workforce Coordination.

### 2.3 Coordination agents
- Capability matching.
- Resource allocation and scheduling.
- Coalition and role management.
- Perception/evidence fusion.
- Execution monitoring.
- Recovery and replanning.

### 2.4 Local agents/services
قد تكون ROS 2 nodes أو finite state machines أو skills أو health monitors أو model-based controllers. لا يشترط LLM. الوكيل المحلي لا يملك سلطة تجاوز السلامة أو عقد المهمة.

### 2.5 External specialist agents
يمكن أن توفرها جهة خارجية لوظيفة ضيقة: تحليل صورة مرض نباتي، تنبؤ حصاد، تحليل صوت/سلوك حيوان، تخطيط مسار، أو تقدير صيانة. تظل النتيجة رأياً/دليلاً مقترحاً حتى التحقق، وتبقى السلطة التشغيلية لدى FarmWeave والسياسات البشرية.

## 3. Lifecycle الموحد للمهمة

`Intent → Goal Proposal → Decomposition → Capability Match → Resource Reservation → Coalition/Assignment → Validate → Human Approval (if needed) → Dispatch → ACK → Execution Monitoring → Outcome Evidence → Verify → Close/Resume/Recover`.

### 3.1 قواعد تصميم
- Mission وTask وGoal منفصلة.
- Task graph supports depends_on, precedes, parallelizable, mutually_exclusive, resource requirements, and deadlines.
- Resource commitment has owner, lease, expiry, scope and fencing epoch.
- Every plan has a state snapshot/version and assumptions.
- proposals do not mutate committed mission state.
- commit and dispatch are distinct transactions/stages.
- execution confirmation differs from protocol acknowledgement.
- completion needs outcome criteria; not every task can be sensor-verified, some need human confirmation.

### 3.2 Proposed state machine

`DRAFT, PROPOSED, VALIDATING, WAITING_APPROVAL, READY, RESERVED, DISPATCHED, ACCEPTED, RUNNING, PAUSED_SAFE, INTERRUPTED, BLOCKED, FAILED, UNKNOWN, VERIFYING, COMPLETED, CANCELLED, EXPIRED`.

`UNKNOWN` means effect may have occurred but authoritative evidence is missing. Reconcile state before retry. Never blindly replay a non-idempotent actuator/task command.

## 4. Decision pipeline

1. Agent/human produces typed Observation or Proposal.
2. Input validator checks schema, source, freshness and authority.
3. Domain verifier checks agronomic/animal/operational constraints.
4. Capability engine matches skill, asset configuration, location, payload, energy and environment.
5. Scheduler checks temporal and resource constraints.
6. Policy engine applies risk tier and approval requirement.
7. Human approves if policy requires.
8. State service commits decision and reservations.
9. Command gateway dispatches to Adapter.
10. Execution events are ingested and reconciled.
11. Outcome evidence is assessed; task closes or enters recovery.

## 5. Multi-agent strategy: hybrid, not dogmatic

### Use LLM/Agentic AI for
- natural-language intake;
- context summarization with citations/provenance;
- planning proposal generation;
- selecting relevant specialist agent/tools;
- explanation and support for operator;
- comparing alternatives where objective is fuzzy.

### Use deterministic/optimisation methods for
- hard deadlines, resource constraints, task scheduling;
- budget, water, energy and capacity allocation;
- compatibility and permission checks;
- command validation;
- state machine and recovery transitions.

### Use learned policies (MARL/RL) only when
- environment and objective are formalized;
- safe exploration/simulation is possible;
- a classical baseline exists;
- generalization and sim-to-real gap are evaluated;
- policy is bounded by an independent safety/authority gate.

## 6. Shared State: data zones

- Registry: assets, sensors, people, fields, barns, equipment.
- Capability: skills, active configuration, limits, evidence/version.
- Operations: mission/task graph, status, assignments, commitments.
- Observations: raw/normalized readings, source/time/location/quality.
- Beliefs: derived claims with evidence links and validity intervals.
- Governance: proposals, approvals, denials, human directives.
- Commands: request/ACK/telemetry/status/unknown/reconciliation.
- Outcomes: evidence and verification conclusion.
- Audit: who/what/when/why, schema/model/adapter version.

Do not store official state in LLM memory. The LLM context is a derived view, time-bounded and permissioned.

## 7. Dynamic coalitions and roles

Coalition contains members, roles, lead/follower relations, mission link, resource reservations, joining/leaving policy, expiry, safe checkpoints and evidence. Membership can change, but commitments cannot disappear. A leader change is a governed transaction with epoch increment to avoid split-brain. Human members have consent, qualification, shift, workload and stop/refusal semantics.

## 8. Cross-domain example

A UAV observes a suspected crop-stress zone. A Perception Agent returns a tagged observation, not a spray command. Crop Agent correlates weather, soil, growth stage and prior observations. A ground robot or worker is tasked to inspect. The Agronomist confirms diagnosis and treatment. Resource/Weather Agent checks water, chemical inventory and weather window. Mission Agent schedules a suitable tractor/implement or compatible application drone only if the equipment and legal interface support it. Harvest/logistics missions continue in parallel but may compete for workers or energy; scheduler resolves conflicts. After execution, application records and follow-up observations form outcome evidence.

## 9. Human authority model

Human roles: farm owner/manager, operator, agronomist, livestock specialist, veterinarian, maintenance technician, worker, safety officer. Permissions are role/action/asset/zone/time scoped. High-risk actions require approvals by designated roles. Humans can pause, reject, override plan priority or take manual control. Each action is audited. Do not infer human location/identity from untrusted robot data.

## 10. First implementation shape

Start with a modular monolith with clear packages and typed interfaces. Use asynchronous events for device observations; transactional state management for committed tasks; a durable event journal; a small agent runtime; and external workers for expensive model calls. Extract services only when independent scaling, fault isolation, deployment or ownership requires it.


## 12. التنفيذ المنجز في v0.10.0 وما لا يزال تصوراً

### ما أصبح موجوداً في الكود
- `AgentAdapter` و`AgentContext` و`AgentTaskSpec` وعقود نتائج التشغيل.
- Registry صريح للوكلاء المبنيين داخل التطبيق؛ سجلات الوكلاء الخارجية لا تصبح كوداً قابلاً للتنفيذ.
- رسم DAG من تسع خطوات متخصصة، مع تشغيل الموجات المستقلة بالتوازي، وحد أقصى قابل للضبط. بعد الناقد الحتمي يعمل محلل الأدلة وناقد السلامة المعتمدان على النموذج بالتوازي وبسياق مباشر منفصل؛ لا يقرأ أحدهما مخرجات الآخر.
- متخصصو جودة الأدلة ودلالات المستشعرات ومطابقة القدرات ونية الفحص والناقد الحتمي وبوابة السياسة والمنسق، إضافة إلى محلل ميداني وناقد نموذج اختياريين.
- سجل دائم لتشغيل الفريق وخطواته وأحداثه، وربط المقترح بالتشغيل.
- فشل أي متخصص حتمي مطلوب يمنع المقترح. فشل مراجع نموذج اختياري ظاهر كحالة `DEGRADED` ولا يغيّر قرار السياسة. كل النتائج استشارية ولا توجد صلاحية كتابة/موافقة/إرسال/تحكم للوكلاء.
- المراجعان النموذجيان يستخدمان Model Gateway نفسه؛ الفصل الحالي في الدور والسياق وليس ضماناً لاختلاف النموذج أو المزوّد.

### ما يبقى على خارطة الطريق
التصورات الأوسع في الفصول السابقة — وكلاء المحاصيل والماشية والصيانة واللوجستيات، تحسين الموارد، تشكيل الائتلافات، توزيع الأسطول، والتنسيق عبر عدة مواقع — لم تُنفذ بعد. كذلك لم تنفذ ذاكرة وكيل مستقلة أو أدوات عامة أو إعادة تخطيط ديناميكية أو استئناف durable أو تكامل A2A/MCP wire أو تحقق ميداني. لا تستخدم أسماء هذه المكونات كدليل على وجودها في الإصدار الحالي.

المرجع التنفيذي التفصيلي: `docs/integration-guides/MULTI_AGENT_RUNTIME_AR.md`.
