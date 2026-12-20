# FarmWeave Connect Fabric — Robot, Sensor, Agent and Model Gateways

**قرار معماري ملزم:** FarmWeave يبني نقاط الالتقاء والعقود الداخلية، ويستقبل الأجهزة والخدمات الخارجية بواسطة Drivers/Adapters/Gateways قابلة للتبديل. لا يوجد بروتوكول واحد يوصل كل شيء.

## 1. المعمارية ذات المداخل الأربعة

### 1.1 Robot Connect — قبول الروبوتات والآلات

الغرض هو استيعاب أصول روبوتية غير متجانسة دون فرض ROS 2 أو بروتوكول واحد على الجميع. واجهة FarmWeave الداخلية يجب أن تقدم مجموعة وظائف عامة، بينما يبقى Adapter خاصاً بكل جهاز أو عائلة أجهزة.

**الوظائف الداخلية المرشحة:**
- register/unregister asset;
- discover/report capabilities and active configuration;
- health/status/diagnostics;
- localization/pose/map frame metadata;
- skill catalog and skill invocation;
- mission/task acceptance or rejection;
- command dispatch with command_id, expiry, preconditions and context version;
- acknowledgement and execution events;
- safe pause/resume/cancel only when supported;
- fault and recovery reporting;
- evidence streams and log references.

**لا نوحد:** motor currents, joint commands, trajectory controllers, flight setpoints, crop-treatment dosing, native emergency stops. تبقى هذه في driver/controller الأصلي أو في safety-rated architecture.

**Adapters المحتملة:**

| واجهة/تقنية | مجال استخدامها | قيد أساسي |
|---|---|---|
| ROS 2 actions/services/topics | روبوتات لديها ROS 2 أو bridge موثق | لا تجعل كل OEM robot ROS-compatible |
| ros2_control | تكامل sensors/actuators/systems داخل ROS 2 | hardware plugin يحتاج تنفيذ/driver مناسب |
| MAVLink | autopilot/UAV/vehicle يدعمه | لا تفترضه في كل درون زراعي تجاري |
| VDA 5050 | AMR/mobile robot fleet التي تتبناه | نطاقه ليس الجرارات/الطائرات/الألبان |
| ISO 11783/ISOBUS | جرار وأداة/terminal متوافقة وظيفياً | افحص combination والـfunctions في AEF |
| OEM APIs/SDKs | telemetry/mission/control functions المنشورة | راجع terms, access scopes, rate limits, version |
| OPC UA/Modbus/CAN/serial/Ethernet | معدات صناعية وأجهزة ثابتة/متحكمات عند توثيقها | البروتوكول لا يكفي دون register map وsafety analysis |
| custom SDK/adapter | أي أصل لديه interface موثق أو driver قابل للتطوير | تكلفته وتبعيته يجب أن تكون صريحة |

### 1.2 Sensor Connect — استقبال أي مستشعر بموصل موثق

لا تختزل المستشعر في قيمة. Sensor Connect مسؤول عن إدخال بيانات القياس والمشهد والحدث وتوحيد معناها وحدود جودتها.

**أنواع المصادر:**
- analog/digital/4–20mA/pulse inputs عبر DAQ/PLC gateway;
- I2C/SPI/UART/USB/serial/RS-485;
- Modbus RTU/TCP, OPC UA;
- CAN/CANopen/J1939 where appropriate;
- MQTT, HTTP/REST, WebSocket;
- ROS 2 topics;
- OGC SensorThings API;
- OEM telemetry/cloud API;
- cameras, RGB/multispectral/thermal, LiDAR, GNSS/RTK, IMU;
- RFID/ear tags/activity/weight/milk/feed/environment sensing;
- worker observations and manual measurements.

**Sensor Driver Contract:**
1. Identify device and firmware/model.
2. Define physical/electrical and protocol connection.
3. Read raw values/images/events with timestamps.
4. Publish units, scale, coordinate frame, sensor location and metadata.
5. Include calibration/uncertainty/quality flags when available.
6. Detect stale data, disconnection, out-of-range values and clock drift.
7. Preserve raw evidence or source reference where lawful/feasible.
8. Declare read-only vs tasking/actuation capability.
9. Provide versioned schema and conformance tests.

**Observation envelope:**

```json
{
  "observation_id": "obs-uuid",
  "source_id": "sensor-or-system-id",
  "asset_id": "asset-id",
  "observed_at": "2026-12-16T08:12:31.450Z",
  "received_at": "2026-12-16T08:12:31.610Z",
  "location": {"frame": "farm-map", "coordinates": [0, 0]},
  "quantity": "soil_moisture",
  "value": 0.23,
  "unit": "m3/m3",
  "calibration_ref": "calibration-id-or-null",
  "quality_flags": ["valid"],
  "freshness_seconds": 0.16,
  "provenance": {"driver": "example-driver", "version": "0.1.0"},
  "schema_version": "1.0.0"
}
```

القيم في المثال توضيحية فقط. لا تستنتج confidence أو calibration إذا لم يوفرها الجهاز أو إجراء معايرة معروف. سجل الزمن الملاحظ منفصلاً عن زمن وصول البيانات.

### 1.3 Agent Gateway — قبول وكلاء الجهات الأخرى

الغرض هو السماح لوكيل متخصص من FarmWeave أو من منافس/مورّد/جامعة أن يشارك في مهمة ضمن صلاحيات واضحة.

**أنماط الربط:**
- A2A agent-to-agent task/message interaction where supported.
- REST/gRPC/WebSocket/Webhooks عبر adapter.
- SDK أو API خاص بالمورد.
- MCP tool server عندما يعرّض المورد أدوات أو موارد للنموذج/الوكيل.
- human-mediated/manual integration عندما لا تتوفر واجهة آلية؛ لا نُسميها autonomous integration.

**External Agent Manifest:**
- agent_id, provider, version, endpoint, protocol, auth method;
- capability/skill declarations and input/output schemas;
- supported languages/modalities;
- latency/timeout/reliability expectations;
- data residency/privacy/confidentiality terms;
- permissions and allowed data scopes;
- prohibited actions;
- provenance and trace identifiers;
- fallback/disable/health-check behavior.

**Trust model:**
- External agent output is untrusted input.
- It may return a proposal, analysis, classification or plan fragment.
- It cannot write the authoritative mission state directly.
- It cannot dispatch physical commands directly.
- It cannot self-grant new scopes or call unapproved tools.
- Its output passes schema validation, policy validation, domain checks and human approval where needed.
- A competitor agent may be better at a narrow function; FarmWeave can route that function to it while retaining the mission lifecycle, state, evidence, permissions and audit.

### 1.4 Model Gateway — تبديل النماذج والمزودين

يوحد الوصول إلى:
- local models on workstation/edge/server;
- open-weight models served locally;
- commercial model APIs;
- specialized vision/speech/embedding/reranking providers;
- farm-specific fine-tuned models where legally and technically feasible.

**Provider abstraction:** model capability, input modality, context limit, max output, tool support, structured output, streaming, rate limits, pricing, latency, region/data residency, retention policy, version/deprecation, fallback.

لا تدّع أن نماذج مختلفة مكافئة لمجرد أنها تملك API متشابهاً. عند التبديل نفذ evaluation and regression tests، خصوصاً للوظائف ذات التأثير على المهمات.

## 2. MCP مقابل A2A مقابل Robot API

| السؤال | الوسيلة المناسبة غالباً |
|---|---|
| هل أريد من نموذج/وكيل أن يستدعي أداة أو يقرأ مورداً؟ | MCP أو internal typed tool API |
| هل أريد من وكيل مستقل خارجي استقبال مهمة وإرجاع حالة/نتيجة؟ | A2A أو REST/gRPC adapter |
| هل أريد قراءة كاميرا/حساس؟ | driver/protocol/OEM API/ROS topic/SensorThings عند وجوده |
| هل أريد تنفيذ skill على روبوت ROS؟ | ROS 2 action/service/driver |
| هل أريد التحكم في autopilot متوافق؟ | MAVLink/native autopilot interface ضمن الصلاحيات |
| هل أريد بيانات/وظائف جرار ومعدة متوافقة؟ | ISOBUS/OEM API وفق الوظائف المدعومة |
| هل أريد إدارة AMR fleet متوافق؟ | VDA 5050 أو backend/adapter مدعوم |

MCP ليس معياراً لتنسيق أساطيل الروبوتات. A2A ليس نظام سلامة ولا صلاحيات تشغيل. ROS 2 لا يحل تلقائياً واجهة OEM مغلقة. SensorThings لا ينشئ driver لحساس مجهول.

## 3. العقد الموحد الداخلي — لا تفرضه على البروتوكول الخارجي

يُعرّف FarmWeave داخلياً الكيانات والعمليات والنتائج. كل Adapter يترجم من واجهة الطرف إلى هذا العقد والعكس، مع المحافظة على semantics وعدم ادعاء قدرة لا يدعمها الطرف.

**أهم قاعدة:** Capability-based translation. لا تعرض skill في FarmWeave إلا إذا كان Adapter يملك دليلاً أنها مدعومة في model/firmware/configuration المحدد.

## 4. درجات التكامل — متعددة المحاور، لا سلم واحد

لا نستخدم maturity level واحداً؛ لأن جهازاً قد يقدم telemetry ممتازاً لكن بلا أوامر، وآخر يقبل مهمة عالية المستوى مع بيانات محدودة.

لكل asset/provider سجل مستقل:
- **Discovery:** unknown / manually registered / discoverable.
- **Read access:** none / sampled / streaming / historical.
- **Task interface:** none / request / accepted mission API / execution state.
- **Control scope:** no write / configuration only / bounded task commands / native control bridge (authorized).
- **Evidence:** none / protocol ack / telemetry / independently verified outcome.
- **Safety assurance:** unassessed / assessed / validated in bounded operating domain / certified component where applicable.
- **Connectivity:** cloud only / LAN / edge-local / offline-capable.
- **Support status:** vendor supported / community / internal maintained / deprecated.

بهذا يمكن للعميل أن يرى بدقة ما هو متاح لكل جهاز وما لا يمكن فعله.

## 5. Integration Acceptance Gate

قبل اعتماد أي روبوت أو حساس أو PLC أو وكيل خارجي:
1. model/nameplate/vendor/device class and firmware confirmed;
2. API/protocol/SDK license and legal access verified;
3. capabilities and operating domain documented;
4. exact read/write/control permissions established;
5. schema, units, coordinates, time semantics and calibration known;
6. adapter version and test evidence registered;
7. authentication, authorization and secrets lifecycle implemented;
8. timeout, disconnection, stale data, duplicate messages and recovery tested;
9. safety boundary, E-stop/local controller and human handover defined;
10. real device/provider integration test passed and limitations published.

أي جهاز يفشل جزءاً من البوابة يسجل كـunsupported/partial/manual-only؛ لا نمنحه تصنيفاً أعلى بالتمني.

## 6. Replaceability and exit test

لكل Adapter/provider:
- provider contract versioned;
- no vendor-specific fields leak into canonical domain model except namespaced extension;
- export state/evidence and mapping;
- provider can be disabled without corrupting core state;
- replacement adapter can replay a conformance suite;
- test provider outage, credential expiry, API schema change, rate limit and account suspension;
- document whether user can keep using already acquired hardware without vendor cloud.

## 7. معايير القبول البرمجية

- contract/schema tests;
- adapter conformance tests;
- integration tests against real or vendor sandbox device;
- simulator/test-double clearly tagged;
- fuzzing/malformed payload and timestamp tests;
- authz tests proving denied operations stay denied;
- network partition and replay tests;
- no direct physical control from arbitrary model output;
- reproducible logs and audit IDs.
