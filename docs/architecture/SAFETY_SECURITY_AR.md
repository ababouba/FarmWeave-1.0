# Autonomy, Safety, Cybersecurity and Operational Resilience

## 1. الاستقلالية متعددة الطبقات

FarmWeave لا يساوي Autonomous Robot. يجب تصنيف الاستقلالية لكل جهاز ولكل skill ولكل منطقة ولكل مهمة.

- Device autonomy: استقلال المتحكم المحلي في الملاحة/المهارة.
- Mission autonomy: قدرة FarmWeave على تخطيط المهمة وتخصيصها وإعادة ترتيبها.
- Agent autonomy: حرية الوكيل في تحليل/اقتراح الخطط ضمن أذونات.
- Operational autonomy: مستوى تدخل العامل والموافقة المطلوبة.

هذه محاور منفصلة. يمكن لجرار أن يكون مستقلاً في مسار ميداني لكنه لا يقبل Mission Dispatch من FarmWeave. ويمكن لوكيل ذكي أن يخطط باستقلال لكنه لا يملك سلطة تنفيذ.

## 2. أوضاع التشغيل

| الوضع | ما يحدث | حدود |
|---|---|---|
| Observe | قراءة/مراقبة/تسجيل | لا كتابة |
| Recommend | اقتراح خطة | لا إرسال أوامر |
| Approve-to-dispatch | إرسال بعد موافقة | موافقة حسب الدور والمهمة |
| Bounded autonomy | مهمة محددة في منطقة/وقت/قيود | مراقبة وحالة إيقاف محلي |
| Native autonomy supervision | جهاز OEM ينفذ محلياً وFarmWeave يدير التداخل | لا يتجاوز OEM safety |

يمكن أن تعمل مزرعة واحدة بمستويات مختلفة. لا ترفع الاستقلالية لمجرد توفر LLM.

## 3. safety layers

1. **Intrinsic and native safety:** E-stop, guards, collision sensors, speed limits, safe state, local controller, flight geofence and failsafe.
2. **Operational safety:** zones, access rules, human/animal proximity, weather limits, route clearance, exclusion zones, supervision.
3. **Mission safety policy:** validate task, skill, asset, conditions and approvals.
4. **AI safety/verification:** detect invalid proposals, uncertainty, stale data, conflict; auxiliary only.
5. **Incident response:** safe stop, manual intervention, recovery, evidence preservation and reporting.

A Safety Agent is not a safety-rated controller. It may advise, veto at the software policy level, or request a stop, but not replace local certified safety functions.

## 4. Human, animal and environmental protection

- Define safe zones and crossing protocols for workers and vehicles.
- Human presence information has source and freshness; do not assume camera detections are infallible.
- Animal movement and welfare create additional uncertainties; livestock systems remain native and veterinary oversight remains.
- Poultry zones require biosecurity segmentation and cleaning/disinfection process before a mobile asset crosses zone boundaries.
- Chemical application requires crop/chemical/legal label constraints and authorised agronomist approval; no LLM-generated dosage.
- UAV operation requires aviation permissions, weather limits and trained operator requirements in the operating country.
- Do not assume robotic picking is safe around workers and fragile produce without task-specific validation.

## 5. Command safety lifecycle

Every physical command must have:
- command_id and idempotency semantics;
- originating mission/task/decision/proposal IDs;
- target asset and adapter version;
- skill and parameter schema;
- authorization scope and approver if needed;
- preconditions and validity window;
- zone/geofence/operating envelope;
- resource reservations;
- timeout and cancellation semantics;
- local safety and emergency-stop path;
- ACK state separately from execution state;
- reconciliation strategy on timeout/partition.

Never retry blindly. If a command may have executed but no response arrived, mark UNKNOWN and reconcile using telemetry/device logs/operator confirmation.

## 6. Network resilience

- Edge-first operation for local farm functions.
- Durable local event journal with event IDs and monotonic sequence where possible.
- Cache last approved plans but validate their expiry and environmental preconditions before use.
- Connectivity quality and data freshness affect mission eligibility.
- Leases/fencing epochs prevent duplicate resource ownership.
- Queue remote updates; reconcile conflicts using explicit authority rules.
- On split-brain, use conservative policy: do not dispatch conflicting physical actions.
- Local safe behavior survives cloud outage.

No distributed event system guarantees exactly-once physical effects merely because message delivery is acknowledged. Design for idempotency where possible, deduplication, UNKNOWN state and reconciliation.

## 7. Cybersecurity/OT

- Separate enterprise IT, farm OT, robot control and public cloud segments.
- Device/service identities; mutual authentication for supported links.
- RBAC and ABAC with least privilege.
- Short-lived tokens and secret vault; never pass long-lived credentials to LLM context.
- Signed and auditable command origins.
- Allowlist outbound/endpoints; no arbitrary code from external agents.
- Secure update and rollback processes where supported.
- Dependency and container scanning; software bill of materials.
- Backup and tested restore of mission state and configuration.
- Data governance for workers, animal records and farm IP.
- Rate limits, quotas, timeouts and circuit breakers for external agents/models.
- Treat third-party agent cards, tool descriptions, sensor strings, camera OCR and model outputs as untrusted data.

MCP server access and tools can expose sensitive data or actions; require user/role authorization, consent, scoped tokens and explicit tool policies. A2A peer identity and capability manifest must be verified under a trust policy.

## 8. Standards are inputs, not certificates

Potentially relevant standards include ISO 18497:2024 for safety of highly automated agricultural machinery; ISO 25119 for safety-related parts of control systems in agricultural machinery; IEC 62443 for industrial automation cybersecurity; relevant ISO 10218/TS 15066 for industrial collaborative robot applications where applicable; and UAV aviation rules in the country of operation. The exact edition, national adoption and applicability must be checked by a qualified safety/regulatory specialist before deployment. Mentioning a standard in this document does not certify compliance.

## 9. Security and safety acceptance gates

Do not enable autonomous write/actuation unless all are complete:
- hazard/risk assessment for the exact operation and site;
- machine and site safety functions tested independently;
- adapter permissions verified;
- authentication/authorization and audit enabled;
- command preconditions and expiry validated;
- human emergency stop/handover trained;
- offline/disconnect and recovery behavior tested;
- incident and rollback plan tested;
- operating procedures and local law verified.

## 10. Fail-safe product behavior

If an integration cannot prove its state, capabilities, permissions or safety preconditions, FarmWeave degrades to monitor/recommend/manual mode. The platform must be comfortable saying **not supported**, **read-only**, **unknown**, or **requires operator**. This is a reliability feature, not a product weakness.
