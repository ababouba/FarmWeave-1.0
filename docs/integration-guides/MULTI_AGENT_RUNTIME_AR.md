# دليل تشغيل Multi-Agent في FarmWeave — v0.10.0

## 1. الهدف والنطاق

هذا الإصدار ينقل FarmWeave من وكيل فحص حتمي واحد إلى **فريق متخصصين منسق عبر رسم اعتماد DAG**. الهدف ليس إنشاء وكلاء أحرار يتبادلون الأوامر، بل تقسيم قرار محدود إلى تخصصات قابلة للاختبار، مع توثيق كل نتيجة، ومنع الوكلاء من امتلاك الحالة الرسمية أو صلاحيات التنفيذ.

المسار الحالي محصور في فحص محاكى يعتمد على ملاحظة `soil_moisture` بوحدة `m3/m3`، وبيانات مصنفة `SIMULATED` حديثة، وأصل روبوت محاكى جاهز يعلن `inspect_zone`. ليس هذا تشخيصاً زراعياً ولا تكاملاً ميدانياً.

## 2. بنية التنفيذ

- `app/gateways/agent/contracts.py`: عقود `AgentContext` و`AgentAdapter` و`AgentTaskSpec` ونتائج الخطوات والتشغيل.
- `app/gateways/agent/registry.py`: قائمة سماح للكائنات المنشأة من كود موثوق. سجلات الوكلاء الخارجيين في قاعدة البيانات تبقى بيانات وصفية ولا تُحمّل ككود.
- `app/gateways/agent/specialists.py`: تعريف المتخصصين وحدود مدخلاتهم ومخرجاتهم.
- `app/gateways/agent/orchestrator.py`: رسم الاعتماد، تشغيل الموجات المستقلة بالتوازي، تجميع النتائج بترتيب ثابت، فرض غلاف الثقة والصلاحية.
- `app/gateways/model/`: تنفيذ `complete_json` للمزوّدين المدعومين عند تفعيل مراجعي النموذج الاختياريين.
- `FarmWeaveService`: يقرأ حالة النظام، يبدأ سجل التشغيل، يحفظ كل خطوة وحدث، يطبق قرار السياسة، ثم ينشئ المقترح في معاملة قاعدة بيانات واحدة. الوكلاء لا يكتبون إلى المهمات مباشرة.

## 3. رسم الوكلاء الحالي

```text
Wave 1 — Independent / Parallel
  ObservationQualityAgent
  SensorSemanticsAgent
  CapabilityMatcherAgent

Wave 2 — Proposal
  InspectionIntentAgent  <- Wave 1

Wave 3 — Deterministic Challenge
  IndependentCriticAgent <- evidence + semantics + capability + intent

Wave 4 — Parallel Model Review (optional; disabled by default)
  LLMFieldAnalystAgent     <- evidence + semantics + deterministic critic
  LLMSafetyChallengerAgent <- intent + deterministic critic
  # Independent direct inputs; neither reviewer sees the other's output.

Wave 5 — Governance
  PolicyGateAgent <- deterministic gates + both model-review statuses/findings

Wave 6 — Coordination
  MissionCoordinatorAgent <- policy decision + proposal

FarmWeaveService validates and commits eligible proposal -> WAITING_APPROVAL
```

الوكلاء الثلاثة في الموجة الأولى لا يحتاج أحدهم إلى نتيجة الآخر؛ لذلك ينفذون بالتوازي ضمن `FARMW_AGENT_MAX_PARALLELISM`. يعتمد `InspectionIntentAgent` على نتائج الفحوص الأولية. الناقد الحتمي يراجع المقترح من مسار مستقل عن الوكيل الذي أنشأه. بوابة السياسة حتمية، والمنسق لا يملك سوى تجميع قرارها.

مراجع النموذج اختيارية ومقصورة على النصوص المنظمة. محلل الأدلة وناقد السلامة يعملان بالتوازي بعد اكتمال الناقد الحتمي، ويستلمان مدخلات مباشرة مختلفة محددة في `AgentTaskSpec`. لا يستهلك أي منهما مخرجات الآخر. كلاهما يستخدم Model Gateway المضبوط نفسه؛ لذلك هذا فصل أدوار ومدخلات، وليس دليلاً على استقلال مزودين أو نموذجين مختلفين. تجمع Policy Gate النتائج والحالات وتظهر `COMPLETED` أو `PARTIAL` أو `DEGRADED` أو `DISABLED_OR_UNAVAILABLE`. يستطيع المراجع إضافة تحذير، لكنه لا يستطيع منح الموافقة أو تجاوز منع حتمي. إذا لم يُفعّل النموذج، تسجل كل خطوة `SKIPPED` ويستمر المسار المحلي الحتمي.

## 4. عقد الوكيل

كل Adapter يعرّف على الأقل:

- `agent_id` ضمن مساحة `farmweave.agent.*`.
- `name`, `version`, `role`, `kind`, `description`.
- `required_permissions` و`optional`.
- `run(context) -> dict` يعيد كائناً قابلاً للتسلسل JSON.

`AgentContext` للقراءة فقط من منظور العقد: `run_id`, `observation`, `assets`, `prior_outputs`, و`model_gateway` الاختياري. `prior_outputs` يتضمن المخرجات المباشرة المصرح بها في اعتماد المهمة فقط، لا لوحة عالمية يقرأ منها كل وكيل. لا يُمرر اتصال قاعدة البيانات، أو كائن الخدمة، أو محول روبوت، أو API للتحكم. لا يُسمح للوكيل بتغيير المهمة أو اعتمادها أو إرسال أمر.

لا يُفعّل Adapter بمجرد تسجيل بياناته في قاعدة البيانات. يجب إنشاء مثيله وإدخاله صراحة في `AgentRegistry` من كود التطبيق، ثم إضافة اختبارات عقد وحدود وسلامة.

## 5. الحوكمة وحدود الثقة

1. جميع مخرجات runtime يعاد فرضها مركزياً على `authority=ADVISORY_ONLY` و`execution_enabled=false`؛ لا يعتمد هذا الحاجز على نص Prompt فقط.
2. مخرجات النموذج غير موثوقة. يقرأ المتخصص حقولاً محددة من JSON ويتجاهل الحقول الإضافية، ولا يسمح بتمرير أي command أو tool call.
3. القرار النهائي حول إنشاء اقتراح المهمة يصدر من `PolicyGateAgent` الحتمي، ثم تتحقق الخدمة مرة أخرى عند الكتابة.
4. المهمة الناتجة عن المسار الحالي تبقى `WAITING_APPROVAL`. لا توجد موافقة ذاتية أو dispatch تلقائي من الوكلاء.
5. Guest DEMO لا يفعّل استدعاءات النماذج أو الوكلاء الخارجيين.
6. تعطل أي متخصص حتمي مطلوب يؤدي إلى `DEGRADED_BLOCKED` ويمنع إنشاء المقترح. فشل مراجع النموذج الاختياري لا يمنع وحده المسار الحتمي، لكنه يسجل كفشل ويحوّل حالة مراجعة النماذج إلى `DEGRADED` مع تحذير ظاهر.
7. عند إعادة تشغيل العملية، تُحوّل التشغيلات التي بقيت `RUNNING` إلى `INTERRUPTED`. لا يعاد تشغيل طلب نموذج أو موجة وكيل آلياً.

## 6. السجلات والاستعلام

SQLite schema v11 يضيف:

- `agent_runs`: هوية التشغيل، ملاحظة المصدر، الإصدار، الحالة، المشغّل، قرار الفريق، المهمة والمقترح المرتبطين، الملخص والأخطاء.
- `agent_run_steps`: الوكيل/الدور/الاعتماد/الحالة/المخرجات/المدة/الأخطاء لكل خطوة.
- `agent_run_events`: أحداث مرتبة ومتسلسلة مثل `RUN_CREATED`, `AGENT_STARTED`, `AGENT_COMPLETED`, `RUN_COMPLETED`, و`RUN_INTERRUPTED`.
- `proposals.orchestration_run_id`: ربط المقترح بسجل التنسيق الذي أنتجه.

واجهات القراءة:

- `GET /api/agent-orchestration`
- `GET /api/agent-orchestration/runs?limit=10`
- `GET /api/agent-orchestration/runs/{run_id}`

تشغيل المسار الحالي:

- `POST /api/agents/run` مع `observation_id`.

تمنع قاعدة البيانات إنشاء تشغيل ثانٍ لنفس observation في هذا الإصدار، ويُعاد سجل التشغيل السابق عند تكرار الطلب. إعادة المحاولة الصريحة للتشغيل الفاشل/المتقطع ليست جزءاً من v0.10.0؛ لا تحذف السجلات ولا تغيّر حالة الملاحظة لإجبار النظام على إعادة الطلب.

## 7. تفعيل مراجعي النموذج الاختياريين

الإعداد الافتراضي مغلق:

```dotenv
FARMW_MODEL_PROVIDER=mock
FARMW_AGENT_LLM_ENABLED=0
FARMW_AGENT_MAX_PARALLELISM=4
FARMW_MODEL_TIMEOUT_SECONDS=12
```

لتفعيل OpenAI-compatible من الخادم:

```dotenv
FARMW_MODEL_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=YOUR_SERVER_SIDE_KEY
OPENAI_MODEL=YOUR_CHOSEN_MODEL
FARMW_AGENT_LLM_ENABLED=1
```

أو تفعيل Ollama المحلي:

```dotenv
FARMW_MODEL_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=YOUR_LOCAL_MODEL
FARMW_AGENT_LLM_ENABLED=1
```

`FARMW_AGENT_MAX_PARALLELISM` يقبل من 1 إلى 8. حد النموذج لكل استدعاء مضبوط في الكود، كما يقيّد زمن الاتصال عبر `FARMW_MODEL_TIMEOUT_SECONDS`. المزوّد المُهيأ لا يعني أنه قابل للوصول: الواجهة تعرض أن الاتصال لم يتم التحقق منه حتى ينجح استدعاء حقيقي. قد يؤدي تفعيل مزوّد سحابي إلى إرسال ملاحظة الاستشعار ونتائج الوكلاء السابقة لذلك المزوّد؛ لا تفعّل ذلك قبل مراجعة سياسة البيانات والخصوصية.

## 8. إضافة متخصص جديد

1. حدّد مسؤولية ضيقة لا تتكرر مع متخصص قائم.
2. عرّف المدخلات ومصادر الأدلة والحقول المتوقعة للمخرجات، واجعلها JSON فقط.
3. لا تمرر له `service`, database connection, robot/sensor adapters, credentials أو أدوات عامة.
4. أضف مثيل الكود إلى `build_builtin_registry`.
5. أضف `AgentTaskSpec` مع التبعيات الصحيحة إلى `task_plan`.
6. أضف خطوة في schema الاختبارات أو حدّث عدد المتخصصين المتوقع.
7. أضف اختبار PASS/BLOCK/EXCEPTION، اختبار مخرجات غير موثوقة، اختبار حدود الصلاحيات، واختبار أن الفشل يمنع المقترح إذا كان المتخصص مطلوباً.
8. أضف الترجمة للواجهات والتوثيق.

لا تجعل متخصصاً يحكم على المجال كله. لا تكرر نفس الاستدعاء لنموذج واحد تحت أسماء متعددة وتصفه بأنه استقلال معرفي. المراجعان الحاليان منفصلان في Prompt ومدخلات DAG لكنهما يستخدمان Model Gateway نفسه؛ لم يُنفذ توجيه مزوّد خاص بكل وكيل ولا اتفاق/اختلاف متعدد النماذج. عند الحاجة إلى رأي متعدد النماذج، عرّف مزودين مختلفين بوضوح، وقِس تباين الآراء وموثوقية كل مزوّد، مع إبقاء بوابة السياسة الحتمية هي المرجع.

## 9. لماذا نقتبس من NEXUS دون نسخه؟

استُفيد من أنماط state graph، سجل الأحداث، أثر كل خطوة، bounded parallelism، model routing، والحد الفاصل بين orchestration وspecialist. لم يُنسخ هيكل Next.js/TypeScript/PostgreSQL إلى FarmWeave، ولم تُنقل ادعاءات ذاكرة أو أدوات أو استقلال وكيل غير موجودة في التنفيذ الحالي. هذا الإصدار لا يدّعي أنه يطابق NEXUS أو LangGraph أو Temporal أو A2A.

## 10. ما لم يُنفّذ بعد

- durable resume/replay ونسخ المحاولات (attempt lineage).
- cancellation/time budgets per step وrate limits per provider.
- dynamic planning/replanning وblackboard versioning.
- explicit memory with retention, provenance, deletion and tenant isolation.
- structured tool broker with permission-bound tools, approvals, sandboxing and audit.
- external agent task protocol and verification (A2A); MCP client/server wire interoperability.
- real agronomic models and verified domain knowledge with citations/uncertainty; لا يفسر threshold التجريبي كحاجة ري فعلية.
- simulation/HIL/field evidence for heterogeneous sensors, UAV/UGV, tractors and implement actuators.

هذه نقاط إصدارات مستقبلية، وليست قدرات حالية.
