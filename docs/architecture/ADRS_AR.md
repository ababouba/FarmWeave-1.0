# Architecture Decision Records — FarmWeave

**الحالة:** القرارات أدناه معتمدة عند إغلاق جلسة الاستكشاف. يجب إنشاء ADR جديد عند تغييرها.

## ADR-001 — FarmWeave هو Multi-Agent Robotics Orchestration للزراعة
- Status: Accepted
- Decision: FarmWeave يدمج Heterogeneous Robotics مع Multi-Agent Systems/Agentic AI ومع الإنسان والأنظمة الزراعية.
- Rationale: يحافظ على الفكرة الأصلية ويوضح أن robotics وagentic AI جزءان متكاملان وليس أحدهما إضافة ثانوية.
- Consequence: لا يختزل المنتج في Farm Management Dashboard أو Fleet Manager.

## ADR-002 — Build the Integration Fabric
- Status: Accepted
- Decision: بناء Robot Connect وSensor Connect وAgent Gateway وModel Gateway وعقودها وSDKs الخاصة.
- Rationale: نقاط الالتقاء هي أساس الاستقلال وقابلية التوسع واستبدال الموردين.
- Consequence: كل جهاز/مزود يحتاج Adapter/Driver أو endpoint موثقاً واختبارات قبول؛ لا وعد Plug-and-Play مطلق.

## ADR-003 — External Robots and Machines are First-Class Assets
- Status: Accepted
- Decision: الجهاز الخارجي ليس تابعاً ولا يُستبدل افتراضياً بمنتج FarmWeave. يملك هوية وقدرات وحدوداً ومصدر حالة.
- Rationale: العميل قد يمتلك معدات قائمة ويريد دمجها.
- Consequence: support levels read-only/task/limited control are explicit and per-device.

## ADR-004 — Sensor Connect is a separate ingress domain
- Status: Accepted
- Decision: الحساسات تمر عبر Drivers/Gateways وnormalization إلى Observation contract؛ SensorThings API يستخدم حيث يلائم كواجهة بيانات، وليس Driver عاماً.
- Rationale: اختلاف المصدر والواجهة والمعايرة والتوقيت والوحدات.
- Consequence: sensor quality/calibration/freshness/provenance جزء من البيانات.

## ADR-005 — Third-party agent federation is supported but bounded
- Status: Accepted
- Decision: Agent Gateway يدعم وكلاء FarmWeave ووكلاء طرف ثالث عبر A2A أو API/SDK موثق. MCP يستخدم لأدوات/موارد الوكيل والنموذج، لا كبديل A2A أو تحكم روبوت.
- Rationale: يمكن استخدام وكيل منافس متخصص دون تسليم قلب المنظومة.
- Consequence: external agent produces typed proposals/results, not direct state writes or robot commands.

## ADR-006 — Multi-provider Model Gateway
- Status: Accepted
- Decision: النماذج المحلية والتجارية تتصل عبر بوابة موحدة قابلة للتبديل.
- Rationale: تجنب الاعتماد على نموذج/مورد واحد، ودعم متطلبات الخصوصية والكمون والتكلفة.
- Consequence: كل تغيير نموذج يحتاج regression evaluation؛ لا افتراض تكافؤ السلوك.

## ADR-007 — FarmWeave owns mission state and evidence
- Status: Accepted
- Decision: الحالة الرسمية للمهمات والقرارات والأدلة وسجل التدقيق ملك FarmWeave؛ بيانات الأصول تبقى من مصدرها المعتمد.
- Rationale: لا تكون ذاكرة LLM أو Cloud OEM مصدر الحقيقة للمهمة.
- Consequence: proposals/observations are not direct writes; source authority recorded.

## ADR-008 — Native safety and low-level control remain local
- Status: Accepted
- Decision: لا LLM/MCP/A2A direct motor or flight control. Native robot/PLC safety remains authoritative.
- Rationale: فصل الاستدلال عن التحكم الحرج.
- Consequence: high-level skill APIs only after authorization and safety checks.

## ADR-009 — Edge-first resilient operation
- Status: Accepted
- Decision: local Edge journal, cache, state and reconciliation are first-class; cloud is optional/augmenting.
- Rationale: intermittent farm connectivity and vendor dependency risks.
- Consequence: partition/restore/replay tests are mandatory.

## ADR-010 — Modular Monolith first
- Status: Accepted
- Decision: build clear domain modules in one deployable application initially; split services only when needed.
- Rationale: avoid premature distributed complexity.
- Consequence: module boundaries and contracts must be real from day one.

## ADR-011 — Product is broad; research claim is narrow
- Status: Accepted
- Decision: maintain broad farm ecosystem, but choose one experimentally testable academic contribution.
- Rationale: avoid an unfinishable thesis and unsubstantiated novelty.
- Consequence: run full prior-art review before novelty claims.

## ADR-012 — Customer deployment choices
- Status: Accepted
- Decision: Native, Hybrid, and Orchestration-only configurations supported as long-term product directions.
- Rationale: customer choice and existing installed base.
- Consequence: package/feature matrix, deployment boundaries and support matrix required.

## ADR-013 — No universal plug-and-play claim
- Status: Accepted
- Decision: say “extensible to heterogeneous devices and providers through explicit, testable, replaceable adapters and contracts.”
- Rationale: real hardware differences and closed OEM interfaces.
- Consequence: Integration Acceptance Gate required for every integration.

## ADR-014 — Build one vertical slice first
- Status: Accepted
- Decision: first physical proof includes one real sensor, one controllable/reference robot, human approval, edge core and an agent/model provider; then add second modality.
- Rationale: prove end-to-end architecture before breadth.
- Consequence: no broad fleet claims until physically validated.

## Change process

For each future architecture change record: ID, date, context, alternatives, decision, evidence, consequences, security/safety impact, migration, rollback, owner and validation tests.
