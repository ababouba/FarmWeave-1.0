# FarmWeave — Master Blueprint v3.0

**العنوان:** Multi-Agent Robotics Orchestration for Heterogeneous Smart Farms  
**التاريخ المرجعي:** 16 ديسمبر 2026  
**الحالة:** المرجع الرئيسي المعتمد بعد إغلاق جلسة الاستكشاف.  
**اللغة:** العربية مع تثبيت المصطلحات التقنية الإنجليزية.

---

## 0. القرار التنفيذي

**FarmWeave** منظومة تشغيل وتنسيق زراعي تجمع **Heterogeneous Robotics** مع **Multi-Agent Systems / Agentic AI**، وتربط الروبوتات والآلات الزراعية والحساسات وأنظمة الأتمتة المتخصصة والعمال والخبراء في عمليات زراعية مترابطة.

لا نبني تطبيقاً واحداً يتحكم بكل شيء مباشرة، ولا نكتفي بدمج منتجات تجارية جاهزة. نبني **Integration Fabric + FarmWeave Core** الخاصين بنا: عقوداً داخلية، نقاط اتصال، طبقات تطبيع، نموذج حالة، دورة مهمات، نظام وكلاء، حوكمة، أدلة تنفيذ، Edge Runtime، وواجهات تشغيل. ثم نبني ما يمنحنا تميزاً واستقلالية، ونستوعب الأجهزة والخدمات والوكلاء والنماذج الخارجية عبر Adapters وDrivers وبروتوكولات موثقة.

**المبدأ المؤسس:** Build the orchestration and integration fabric; build proprietary capabilities where they create durable value; integrate replaceable third-party components where they are more mature or economical; never make one vendor, cloud, robot, fleet manager, or model a single point of failure.

## 1. الهوية والنطاق

### 1.1 الاسم

**FarmWeave** — **Multi-Agent Robotics Orchestration for Heterogeneous Smart Farms**.

AMMO (Adaptive Multi-Agent Mission Orchestration) هو خط الأساس البحثي والمعماري الذي ألهم تنظيم المهمات والفرق والحالة المشتركة والحوكمة؛ FarmWeave هو المنتج والتطبيق الزراعي. لا نخلط اسم المنتج مع عنوان مساهمة أكاديمية محتملة.

### 1.2 التعريف الرسمي

FarmWeave is a vendor-neutral, human-governed Multi-Agent Robotics Orchestration platform for heterogeneous smart farms. It integrates agricultural robots, autonomous and assisted machinery, fixed automation, sensing infrastructure, external agents and model providers, and human teams through an owned, replaceable integration fabric and a governed farm mission state.

### 1.3 النطاق الزراعي

نموذج المزرعة المرجعي متنوع ويتضمن:

- Open fields: تهيئة التربة، البذر، التسميد، إزالة الأعشاب، المراقبة، الحصاد.
- Orchards/vineyards: مراقبة الأشجار، الري، إزالة الأعشاب، التقليم بحسب المعدات المتاحة، القطف البشري/الآلي المحدود، نقل الصناديق.
- Greenhouses: المناخ والري والاستشعار والمناولة والعمليات المكررة.
- Livestock/dairy: التعرف على الحيوان، بيانات الحلب، التغذية، دفع العلف، التنظيف، الرصد والمهام البشرية/البيطرية.
- Poultry: التغذية والشرب والتهوية والإضاءة والبيئة وجمع البيض بحسب النظام، مراقبة القطيع، النظافة وBiosecurity.
- Irrigation/water/energy: المضخات والصمامات والخزانات والتدفق والضغط والطاقة.
- Logistics/stores/maintenance: نقل المواد والمحصول، التعبئة، التخزين، التبريد، الصيانة والقطع.
- Human operations: العمال والفنيون والمهندسون الزراعيون والأطباء البيطريون والمديرون.

هذا نطاق المنتج طويل الأمد، وليس وعداً بتنفيذ كل الوحدات في أول إصدار.

## 2. الفكرة الجوهرية: دمج Robotics مع Multi-Agent/Agentic AI

FarmWeave يربط ثلاثة مستويات لا ينبغي الخلط بينها:

1. **Physical/Embodied Systems:** الروبوتات والآلات والحساسات والمعدات والبيئة.
2. **Software Agents and Models:** الوكلاء المتخصصون، الوكلاء المحلية، وكلاء الأطراف الأخرى، LLM/VLM/models وأدواتهم.
3. **Human Agricultural Operations:** أشخاص يملكون خبرة وحقوقاً وصلاحيات وورديات ومسؤوليات وحق الاعتراض أو التوقف.

نحن لا نفرض علاقة واحد-إلى-واحد بين الروبوت والوكيل. قد يخدم وكيل واحد عدة أصول، وقد يكون للأصل أكثر من خدمة محلية، وقد يستدعى وكيل خارجي لمهمة استدلال محددة. والروبوت لا يحتاج إلى LLM داخله كي يكون عضواً في منظومة Multi-Agent؛ قد يكون لديه controller أو state machine أو API مهارات محلية، بينما يجري الاستدلال الأعلى على Edge أو الخادم.

### 2.1 التمييز بين الكيانات

| الكيان | المعنى | الثبات |
|---|---|---|
| Asset / Physical Individual | روبوت، جرار، درون، حساس، PLC، أداة أو محطة | asset_id ثابت؛ حالته تتغير |
| Device/Robot Adapter | برنامج اتصال وتحويل خاص بمنتج/بروتوكول | قابل للاستبدال والإصدار |
| Software Agent | خدمة استدلال أو تخطيط أو مراقبة أو تنفيذ | يمكن ترحيلها أو إيقافها أو استبدالها |
| Agent Provider | جهة داخلية أو خارجية تقدم وكيلاً | حدود ثقة ومزود مستقل |
| Model Provider | نموذج محلي أو API تجاري | قابل للتبديل عبر Gateway |
| Capability | قدرة مشروطة حالياً | تتغير مع الأداة والحمولة والطاقة والطقس والعطل |
| Skill | فعل محدد بمدخلات ومخرجات وشروط | versioned |
| Role | مسؤولية مؤقتة في مهمة أو ائتلاف | قابلة للتغيير |
| Coalition/Team | مجموعة أصول/أشخاص/وكلاء/موارد متعاونة | مؤقتة وقابلة لإعادة التشكيل |
| Mission/Goal/Task | هدف ومحفظة ومهام فرعية واعتماديات | لها دورة حياة وسجل |
| Observation | قياس/معلومة من مصدر ووقت محدد | append-only evidence |
| Belief/Claim | استنتاج من ملاحظات متعددة | ثقة وصلاحية ومصدر |
| Proposal/Decision/Command | اقتراح/قرار معتمد/طلب تنفيذ | كيانات منفصلة |
| Execution Evidence | دليل ما حدث فعلياً | يحتاج تحققاً ومصدرًا |
| Resource/Commitment | طاقة، أداة، منطقة، ماء، وقت، عامل، اتصال وحجز | lease/availability |

الروبوت ليس الوكيل؛ الملاحظة ليست الحقيقة المعتمدة؛ الاقتراح ليس قراراً؛ والقرار ليس تنفيذًا.

## 3. معنى «يقبل أي روبوت وأي مستشعر وأي وكيل»

هذه غاية تصميمية **للاستيعاب الواسع عبر موصلات قابلة للتوسعة**، وليست وعد Plug-and-Play مطلقاً.

- أي روبوت يمكن أن يكون مرشحاً للتسجيل والتكامل إذا توفرت معلوماته وواجهة وصول أو أمكن تطوير Driver/Adapter قانوني وعملي له.
- أي حساس يمكن استيعاب بياناته إذا عُرفت واجهته الكهربائية/الفيزيائية، البروتوكول، الـdriver، المعايرة والوحدات، الزمن، المكان، جودة الإشارة، وطريقة الفشل.
- أي وكيل خارجي يمكن أن يتعاون إذا وفر endpoint/SDK/Protocol موثقاً، وكان من الممكن حصر صلاحياته ومراقبة مخرجاته.
- أي نموذج يمكن توصيله عبر API أو runtime محلي يدعمه Model Gateway، لكن قدرته وتكلفته وخصوصيته وموثوقيته تخضع للتقييم.

إذا كان الجهاز لا يوفر واجهة تحكم، نعرض ما تسمح به قدراته: تسجيل، قراءة، مراقبة، تنبيه، أو تشغيل بشري. لا نزعم القدرة على التحكم فيه. إذا كان الوكيل المنافس مغلقاً ولا يوفر A2A أو API أو طريقة تكامل، لا يمكن ربطه سحرياً؛ يمكن فقط استخدام واجهة بشرية أو عدم دعمه.

## 4. المعمارية العامة

### 4.1 الطبقات

- **L0 — Farm Physical World:** حقول وبساتين وبيوت محمية وحظائر وطرق ومحطات ومياه وموارد وحيوانات وعمال.
- **L1 — Assets and Native Control:** روبوتات ومعدات ومتحكمات OEM وPLC وFlight controller وrobot controller وأنظمة الحلب/التغذية الأصلية.
- **L2 — Connect Fabric:** Robot Connect، Sensor Connect، Machine/PLC Connect، Agent Gateway، Model Gateway، GIS/Weather/Enterprise adapters.
- **L3 — Edge & Data Foundation:** identity، event ingestion، normalization، time/location، local journal، cache، synchronization، security boundaries.
- **L4 — FarmWeave Core:** canonical farm model، governed blackboard/state، mission portfolio، task lifecycle، capability registry، resource ledger، policy/verification، audit/evidence.
- **L5 — Multi-Agent Orchestration:** specialist agents، task decomposition، planning، allocation، coalition management، rescheduling، monitoring، recovery.
- **L6 — Human Operations:** web console، mobile/worker UI، approvals، alerts، incident response، overrides، reports.
- **Cross-cutting planes:** safety, cybersecurity, observability, data governance, agronomic/veterinary constraints, configuration and versioning.

### 4.2 اتجاهات الاتصال

لا تُعطى كل طبقة اتصالاً مباشراً بكل شيء. مصادر البيانات تتجه عبر Connect/Edge إلى نموذج الحالة. اقتراحات الوكلاء تدخل عبر Proposal API. القرارات تمر policy/verification/authority. أوامر التنفيذ تخرج عبر Command Gateway إلى Adapter ثم إلى native controller. النتائج تعود كأحداث وأدلة.

### 4.3 استقلالية الطبقات

- FarmWeave Core لا يعتمد على مزود LLM واحد.
- Mission state لا تخزن داخل ذاكرة النموذج.
- لا تعتمد المهمة على Vendor Fleet Manager واحد.
- Driver/Adapter يمكن استبداله دون تغيير mission domain.
- العميل يستطيع تشغيل النظام Native أو Hybrid أو Orchestration-only.
- Edge يوفر استمرار الوظائف الأساسية عند فقد Cloud/WAN.

## 5. طبقات الالتقاء التي نبنيها

### 5.1 Robot Connect

تقبل أصولاً روبوتية مختلفة عبر Drivers/Adapters. لا تحاول توحيد كل تفاصيل الحركة؛ بل توحد تعريف الأصل والقدرات والمهارات وحالة الصحة والموقع والمهام عالية المستوى والأحداث والأدلة. تحافظ على واجهات التحكم الأصلية ومتطلبات real-time.

الواجهات الممكنة بحسب الجهاز: ROS 2 actions/services/topics وros2_control hardware components، MAVLink في الطائرات/المتحكمات المتوافقة، VDA 5050 في منصات AMR التي تتبناه، ISOBUS في tractor/implement combinations المتوافقة، OEM SDK/API، OPC UA/Modbus/CAN/Ethernet أو serial عبر بوابة صناعية عند السماح بها. لا يوجد بروتوكول شامل لكل الروبوتات.

### 5.2 Sensor Connect

تستقبل حساسات ثابتة ومتحركة، كاميرات، GNSS/RTK، LiDAR، IMU، thermal/multispectral، رطوبة/حرارة/ضغط/تدفق/ملوحة/EC، حساسات حيوانات، telemetry معدات، وHuman observations.

الـDriver يقرأ المصدر الأصلي؛ Normalizer يحول الوحدات والهوية والإحداثيات والتوقيت؛ Quality/Calibration service يطبق metadata المعايرة وجودة الإشارة؛ Observation Store يحفظ البيانات ومصدرها دون استبدال صامت. SensorThings API يمكن أن يقدم نموذج تبادل/وصول موحداً لبيانات الرصد؛ لا يحل محل Drivers أو معايرة الجهاز.

### 5.3 Agent Gateway

يدعم وكيل FarmWeave الداخلي، وكيل طرف ثالث عبر A2A أو REST/gRPC/WebSocket أو SDK موثق، أو خدمة متخصصة من منافس. يوفر discovery/registration، Agent Card/manifest، capabilities، schemas، authN/authZ، request/task state، timeout/cancel/retry policy، data scopes، provenance، audit، version compatibility، quarantine/disable.

الوكيل الخارجي يعمل داخل sandbox منطقي وصلاحيات محدودة. لا يستطيع تغيير mission state مباشرة ولا إرسال أمر حركة. يقدّم proposal أو نتيجة typed، تمر ببوابة التحقق والحوكمة.

### 5.4 Model Gateway

واجهة موحدة إلى نماذجنا أو نماذج مفتوحة ومحلية أو APIs تجارية. تدعم model routing حسب capability/cost/latency/privacy/data residency/fallback، وتسجيل provider/model/version/prompt template/response metadata. يمكن تبديل المزود دون تغيير وكيل المجال. لا نضمن تطابق السلوك عند تبديل النماذج؛ يلزم regression/evaluation.

### 5.5 MCP وA2A

- **MCP:** model/agent-to-tools/resources/prompts (حسب التطبيق). مفيد لعرض أدوات FarmWeave مثل استعلام الحالة أو إنشاء proposal أو قراءة evidence. لا تستخدمه كـrobot motion protocol.
- **A2A:** تفاعل بين وكلاء مستقلين من أطر أو مؤسسات مختلفة، discovery وtasks/messages حيث يدعمها الطرفان. لا يمنح الوكيل الخارجي صلاحية غير محدودة.
- **REST/gRPC/Webhooks/ROS 2/DDS:** تستعمل حين يكون هذا هو البروتوكول الأصلي الأنسب.
- واجهات MCP/A2A adapters لا تلغي security policy داخل FarmWeave.

## 6. المنظومة الزراعية الواقعية

### 6.1 فئات الأصول

| الفئة | أمثلة وظائف | نضج/تحفظ |
|---|---|---|
| Agricultural UAV | استطلاع، تصوير، رش/نثر حيث يسمح القانون والمصنع | تجاري؛ الواجهات والسياسات تختلف |
| Survey UAV | RGB/multispectral/thermal mapping | تجاري ومتخصص |
| Tractor/implements | تجهيز، بذر، تسميد، حصاد، نقل | توجيه دقيق وأنظمة مساعدة/استقلالية محدودة النطاق |
| Autonomous field robots | بذر/إزالة أعشاب/مراقبة صفوف | تجاري لمحاصيل وظروف محددة |
| Orchard/vineyard robots | إزالة أعشاب بين الصفوف، حمل أدوات ومراقبة | تجاري محدود/متخصص |
| Transport AMRs/UGVs | صناديق وحمولات ومرافقة العمال | تجاري ومناسب للـhuman-in-the-loop |
| Tractor-mounted implements | Laser weeding/spraying/mowing | قد تكون آلة مرتبطة بجرار وليست روبوتاً مستقلاً |
| Robotic arms | فرز وتعبئة ومناولة ومحطات ثابتة | ناضجة في بيئات مضبوطة؛ القطف الميداني أصعب |
| Dairy systems | حلب/تغذية/دفع علف/تنظيف | أنظمة تجارية متخصصة ذات OEM software |
| Poultry automation | تغذية/شرب/تهوية/إضاءة/جمع البيض وروبوتات فرشة | أتمتة واسعة؛ الروبوتات المتنقلة متفاوتة |
| Infrastructure | مضخات/صمامات/تبريد/شحن/مخازن | عبر PLC/SCADA/IoT عند توافر الواجهة |

لا تعني القائمة أن كل منتج متوفر في الجزائر أو أن كل شركة تتيح API للتحكم. يجب فحص الموديل والبلد والحقوق ودعم المصنع وقطع الغيار والواجهة.

### 6.2 المعدات والأمثلة التي ظهرت في ملف الفكرة

- DJI Agras: طائرة تطبيق زراعي تجارية؛ لا نفترض أن كل موديل يتيح MAVLink/PX4 أو API مفتوحاً.
- John Deere: بيانات ومهام مرتبطة بمنظومة المصنع؛ AEMP telemetry ليست remote control API.
- FarmDroid FD20: روبوت بذر وإزالة أعشاب متخصص يستفيد من RTK وتسجيل مواقع البذور؛ لا نصفه بأنه رؤية حاسوبية عامة لكل الأعشاب.
- Carbon LaserWeeder: آلة إزالة أعشاب بالليزر/الرؤية تُركب على جرار؛ ليست UGV مستقلاً.
- Burro: منصة نقل/مساعدة ميدانية؛ لا نفترض أن أي ملحق أو تحكم مخصص متاح دون تأكيد الشركة.
- Naïo OZ/TED: روبوتات متخصصة؛ يجب التحقق من استمرار المنتج/السوق/الواجهة. ORIO وJO لا يُدرجان كمنتجين متاحين للدعم بعد إعلان توقفهما في 2026.
- Lely Astronaut/Vector/Juno/Discovery: أنظمة ألبان مستقلة بوظائف أصلية؛ التكامل حسب API والشروط.
- Octopus XO: مثال لروبوت متخصص داخل حظائر الدواجن؛ لا يُعامل كروبوت عام.
- Fruit picking arms/robots: تقدمات بحثية وتجارية محددة؛ لا نعد بقطف عام مستقل لكل المحاصيل.

## 7. Multi-Agent / Agentic AI

### 7.1 الفئات

- Farm/Portfolio Orchestrator.
- Mission Intake and Decomposition Agent.
- Capability/Asset Agent.
- Crop/Orchard/Greenhouse Agents.
- Livestock/Dairy/Poultry Agents.
- Irrigation/Water/Energy Agents.
- Logistics/Storage/Maintenance Agents.
- Resource Allocation and Scheduling Agent.
- Coalition/Role/Leadership Agent.
- Perception and Evidence Fusion Agent.
- Human Workforce Coordination Agent.
- Execution Monitoring/Recovery Agent.
- Safety Policy/Verification Agent.
- External Specialist Agents supplied by third parties.
- Local robot services/agents where useful.

ليس مطلوباً تشغيل جميع هذه الوكلاء كعمليات مستقلة في أول إصدار. يمكن تنفيذها كـmodules أو services ضمن Modular Monolith ثم فصلها عند الحاجة.

### 7.2 اختيار التقنية

- LLM: فهم طلبات البشر، تلخيص، تفسير، decomposition أولي، اقتراحات.
- VLM: فهم صور ومشاهد، مع معايرة ودقة مهمة محددة.
- CP-SAT/MILP/constraint programming: جدولة وتخصيص بحدود صريحة.
- MRTA/CBBA/auction: توزيع المهام وفق خصائص المسألة.
- MARL: بحث تجريبي محدد عند وجود مبرر وحل baseline.
- Rules/Policy engine: التحقق من القيود والصلاحيات.
- ROS 2/native controllers: الحركة وتنفيذ skills الحقيقية.
- Event workflows/state machines: إدارة الأثر التشغيلي والسجلات والتعافي.

لا نستخدم MARL أو GNN أو LLM لمجرد الحداثة. نثبت فائدتها بالمقارنة.

## 8. نموذج المهمة والتشغيل

### 8.1 Lifecycle

`Intent → Goal Proposal → Decomposition → Capability Match → Resource Reservation → Coalition/Assignment → Validation → Human Approval (when required) → Dispatch → Acknowledgement → Execution Observation → Outcome Verification → Close/Resume/Recover`.

### 8.2 حالات المهمة

`DRAFT, PROPOSED, VALIDATING, WAITING_APPROVAL, READY, RESERVED, DISPATCHED, ACCEPTED, RUNNING, PAUSED_SAFE, INTERRUPTED, BLOCKED, FAILED, UNKNOWN, VERIFYING, COMPLETED, CANCELLED, EXPIRED`.

`UNKNOWN` ضرورية عندما تنقطع الاتصالات ولا نعرف هل نفذ الجهاز الأمر. لا نعيد إرسال أمر غير idempotent بصورة عمياء.

### 8.3 الفصل بين الأمر والتنفيذ

- Proposal: اقتراح وكيل أو مستخدم.
- Decision: قرار معتمد وسياساته وسببه.
- Command: رسالة مقصودة للـAdapter.
- ACK: استلام/قبول بروتوكولي؛ لا يثبت الحركة أو النتيجة.
- Execution telemetry: دلائل تقدم من الجهاز.
- Outcome evidence: إثبات أن المهمة حققت شرط النجاح.

أوامر الجهاز تحمل command_id وmission/task IDs وversion/context وvalidity window وidempotency key حيث يدعمها الطرف. عند timeout: استعلم/صالح الحالة قبل retry. إذا كان الطرف لا يدعم idempotency، استخدم manual/verified recovery أو safe stop، ولا تفترض exactly-once physical effect.

### 8.4 المقاطعة والاستئناف

لا تقاطع إلا إذا كانت المهمة interruptible، ووجدت نقطة توقف آمنة، وحفظت checkpoint والحمولة والأداة والموقع والتقدم والاعتماديات والموارد. بعض العمليات الزراعية لا تُقاطع عشوائياً مثل الرش أو الحلب أو جرعة علاجية أو مقطع بذر. تُحدد شروط كل Skill على حدة.

### 8.5 الفرق والقيادة

Coalition مؤقتة مرتبطة بمهمة وهدف، لها أعضاء وأدوار وحجوزات وقيادة وسياسة تغيير. لا يُسحب روبوت أو عامل من التزام دون release/transfer آمن. الإنسان ليس مورداً قابلاً للانتزاع؛ يتطلب التغيير مراعاة الوردية والمهارة والموافقة وحق الرفض.

## 9. Farm Blackboard / Governed State

ليست مجرد Dashboard ولا ذاكرة LLM. تتضمن:

- Farm/field/orchard/greenhouse/barn map and geofences.
- Asset and human registry.
- Capabilities, skills, compatibility and versions.
- Mission portfolio and task graph.
- Coalition and role assignments.
- Resource and commitment ledger.
- Observations, provenance, calibration, confidence/quality, freshness.
- Beliefs/claims and reconciliation.
- Proposals, decisions, approvals and directives.
- Commands, ACKs, execution telemetry and outcome evidence.
- Events, incidents, maintenance and audit.

### 9.1 مصادر السلطة

كل حقل بيانات يحمل authoritative source أو source class. مثال: حالة firmware من OEM؛ قراءة رطوبة التربة من sensor؛ صلاحية مهمة زراعية من policy/خبير؛ قرار المهمة من FarmWeave؛ نتيجة المحصول من قياس/فحص. لا يكتب وكيل مباشرة على الحالة المعتمدة؛ يرسل Proposal أو Observation.

### 9.2 Observation envelope

`observation_id, source_id, asset_id, sensor_id, observed_at, received_at, location/frame, quantity, value, unit, calibration_id, quality_flags, confidence_if_justified, validity, provenance, schema_version, signature/auth_context`.

الثقة النموذجية لا تساوي accuracy أو calibration. لا نخترع confidence رقمياً إذا لم توجد معايرة أو طريقة واضحة.

## 10. Human-in-the-Loop والحوكمة

الإنسان يحتفظ بسلطة:
- تحديد الأهداف والسياسات والميزانية والأولويات.
- اعتماد الأنشطة عالية الخطر أو الكيميائية/البيطرية أو التي تتطلب ترخيصاً.
- رفض أو إلغاء أو تعليق خطة عند الشك.
- توفير ملاحظات ميدانية وتأكيد نتائج.
- التدخل اليدوي والتسليم الآمن.

يجب توضيح سبب الاقتراح، البيانات المستعملة، حداثتها، عدم اليقين، آثار التنفيذ، والبدائل. مستويات التشغيل configurable حسب الأصل والمهمة والموقع.

## 11. الاستقلالية ومرونة العميل

### 11.1 أنماط التشغيل

- **Observe:** قراءة ومراقبة.
- **Recommend:** توصية دون إرسال أوامر.
- **Approve-to-dispatch:** الإرسال بعد موافقة بشرية.
- **Bounded autonomy:** تنفيذ ضمن منطقة ومهمة وحدود مسبقة.
- **Native autonomy supervision:** نظام OEM ينفذ استقلالياً وFarmWeave ينسق الاعتماديات والموارد ويراقب.

لا يوجد وضع يسمح للـLLM بتجاوز interlocks أو safety controller.

### 11.2 خيارات المنتج للعميل

- **FarmWeave Native:** Core وEdge وConnect ووحدات/روبوتات FarmWeave حيث تتوفر.
- **FarmWeave Hybrid:** منتجات FarmWeave + معدات وأجهزة ووكلاء ونماذج من جهات أخرى.
- **FarmWeave Orchestration-only:** العميل يحتفظ بمعداته وأنظمة الموردين ويستخدم طبقة التنسيق.
- **Private/On-prem/Edge/Cloud hybrid:** حسب متطلبات العميل والاتصال والخصوصية؛ قد تختلف الإمكانيات في air-gapped setup.

## 12. الاستقلال عن الموردين

- Core contracts مملوكة ومصدّرة بإصدارات موثقة.
- provider-specific adapters خارج domain model.
- لا single LLM, cloud, fleet manager, OEM API, database.
- self-hosted mode للوظائف الأساسية.
- export/import للبيانات والسجلات والخرائط والمهمات.
- graceful degradation عند فقد مزود خارجي.
- model/agent substitution regression tests.
- hardware abstraction لا تعني أن كل الأجهزة متساوية وظيفياً.
- كل اعتماد خارجي critical له Exit Plan واختبار تعطيل.

## 13. الأمن والسلامة

### 13.1 الأمن

Identity لكل جهاز ومستخدم وخدمة؛ mTLS أو OAuth/token binding حيث يلائم؛ RBAC/ABAC؛ least privilege؛ شبكة OT معزولة عن IT/Internet؛ secure boot/updates حين يدعم الجهاز؛ secrets management؛ signed command/audit؛ data minimization؛ network segmentation؛ backups/recovery؛ vulnerability and dependency management.

أدوات MCP/A2A والأوصاف الخارجية بيانات غير موثوقة. لا تمرر tokens سرية إلى وكيل غير موثوق. لا تعطِ أدوات التحكم الفعلي إلا بعد policy check وتأكيد بشري عندما يلزم.

### 13.2 السلامة

تصميم يراعي سلسلة ISO 18497:2024 ذات الأجزاء المتعلقة بالآلات الزراعية ذات الوظائف الذاتية، وسلسلة ISO 25119 لوظائف التحكم المرتبطة بالسلامة، إضافة إلى معايير/قوانين UAV المحلية ومعايير الروبوتات الصناعية حيث تنطبق. لا يعني ذكر المعايير أن النظام حاصل على شهادة أو أن تطبيقها يغني عن تقييم المخاطر والمطابقة القانونية.

Safety PLC/controller/E-stop/guards/geofences/native collision avoidance تظل مستقلة. Safety Agent طبقة مساعدة غير معتمدة كوسيلة سلامة بحد ذاته.

### 13.3 الزراعة والبيطرة والأمن الحيوي

- لا توصية مبيد/جرعة/خلط/رش دون قانون ومحصول وملصق مادة ومختص وموافقة.
- لا تشخيص أو علاج بيطري آلي دون بروتوكول معتمد وموافقة الطبيب.
- عزل مناطق الدواجن وتطهير المعدات المتنقلة قبل عبور المناطق الحيوية.
- سلامة الغذاء والتتبع وسجلات المدخلات.

## 14. التزامن والشبكة والعمل دون إنترنت

ليس كل مصدر real-time. لكل stream حداثة متوقعة ومعدل sampling/update وtimestamp semantics. Deere AEMP ومصادر OEM الدورية لا تعامل مثل sensor MQTT محلي.

Edge stores local events and task state, caches approved plans, monitors connectivity, prevents stale data from triggering unsafe work, and reconciles upon reconnect. Distributed coordinators use leases/fencing/ownership epochs to prevent double assignment. لا توجد ضمانة exactly-once للأثر الفيزيائي عبر شبكة غير موثوقة؛ يجب كشف UNKNOWN والتصالح.

## 15. الوحدات الزراعية والسيناريوهات

### 15.1 Field operations

استطلاع جوي/أرضي، ربط ملاحظات بالمحصول ومرحلة النمو، فحص أرضي بشري/روبوتي، تخصيص جرار أو أداة متوافقة، جدولة مدخلات، وتوثيق التطبيق.

### 15.2 Orchard and harvest

تقسيم البستان إلى مناطق، توزيع العمال، استخدام UGV للنقل، تبديل الروبوت بين الفرق عند نقطة آمنة، نقل الصناديق للمخزن، تتبع الوزن/المصدر/الجودة. القطف المستقل فقط للمحصول والمنصة المثبتين.

### 15.3 Irrigation

قراءة رطوبة/طقس/تدفق/ضغط، جدولة ري مع توفر الماء والطاقة، تحكم صمام/مضخة عبر controller موثق مع interlocks، ومصالحة التأثير بعد الأمر.

### 15.4 Dairy

استهلاك events وسجلات الحلب والتغذية والنشاط، إنشاء مهمة تفتيش بشرية عند flag، وعدم إصدار تشخيص أو علاج. التنسيق مع النظام الأصلي.

### 15.5 Poultry

مراقبة البيئة والتغذية والشرب والتهوية والبيض والفرشة؛ تنبيه الإنسان عند الانحراف؛ احترام فصل المناطق والتطهير.

### 15.6 Cross-domain day

الطقس يؤخر رشاً أو طيراناً، والري يستخدم مورداً مشتركاً، وحصاد البستان يتطلب النقل والتبريد، وتنبيه حيوان ينشئ فحصاً بشرياً؛ orchestrator يعيد الجدولة دون انتهاك الالتزامات القائمة.

## 16. المنتجات والمكونات الواقعية

أمثلة الأجهزة المذكورة في البحث هي أمثلة على فئات حقيقية وليست قائمة شراء أو ضمان توفر في بلد معين. يجب لكل منتج تدقيق model/firmware/current status/market/API/legal rights/support/spares/safety.

- DJI Agras: طائرات زراعية، مع قيود توفر وواجهات كل موديل.
- John Deere/tractors: توجيه وبيانات معدات وISOBUS، مع فصل telematics عن remote actuation.
- FarmDroid FD20: بذر/weed control RTK في نطاق محاصيل مناسب.
- Carbon LaserWeeder: implement جرار وليس robot mobile مستقل.
- Burro: نقل ومساعدة ميدانية.
- Naïo OZ/TED: منصات متخصصة؛ تحقق من حالة السوق/التوريد.
- Lely Astronaut/Vector/Juno/Discovery: أتمتة متخصصة للألبان.
- Octopus XO: روبوت فرشة/تنظيف في تطبيقات دواجن محددة.
- Fixed arms: فرز/تعبئة/مناولة قبل تعميم القطف.

الروبوتات النادرة/غير الناضجة (قطف عام، humanoids في المزرعة، جرارات مستقلة مفتوحة بالكامل، تفتيش/رعاية فردية مستقلة لكل دجاجة) لا تدخل MVP.

## 17. البروتوكولات والمعايير وموقع كل منها

| التقنية/المعيار | الاستخدام | ما لا تعنيه |
|---|---|---|
| ROS 2 / DDS | software middleware للروبوتات المتوافقة | ليس driver لكل جهاز تجاري |
| ros2_control | hardware interfaces/components/controllers | لا يخلق واجهة OEM غير موجودة |
| MAVLink | telemetry/commands/autopilot للأنظمة المتوافقة | لا يعني DJI/OEM support تلقائياً |
| VDA 5050 | fleet interface لروبوتات mobile industrial التي تتبناه | ليس بروتوكول جرارات/درونات/ألبان شامل |
| ISO 11783 / ISOBUS | tractor-implement data/control functions المتوافقة | لا يضمن كل زوج من الأجهزة متوافقاً |
| AEF Database | فحص وظائف التوافق الفعلية | ليس محولاً بحد ذاته |
| AgGateway ADAPT | agricultural operation data model/exchange | ليس motion control |
| OGC SensorThings API 2.0 | sensing observations/data interoperability | لا يحل محل sensor drivers/calibration |
| MQTT 5 | event/pub-sub transport | لا يحدد وحده معنى بيانات المزرعة |
| Modbus/OPC UA/CAN/Serial | حسب الجهاز والـgateway | لا يكفي وجود protocol دون register map/permissions |
| MCP | agent/model tools/resources | لا يتحكم بحركة الروبوت |
| A2A | independent agent-to-agent tasks/messages | لا يضمن جودة الوكيل أو يرفع صلاحياته |
| HTTP/REST/gRPC/Webhooks | service adapters | كل API خاص ويحتاج contract/security |

الإصدارات المرجعية وتاريخ القطع موثقان في Evidence Register. يجب التحقق منها مجدداً وقت التنفيذ.

## 18. Build / Integrate / Buy / Partner / Defer

| الفئة | القرار النهائي |
|---|---|
| FarmWeave Core + mission semantics + event state | BUILD |
| Robot/Sensor/Agent/Model Connect contracts and SDKs | BUILD |
| Adapters for each supported device/provider | BUILD/INTEGRATE per case |
| Edge runtime/offline/reconciliation | BUILD |
| Capability registry/skills/acceptance gate | BUILD |
| Orchestration/policies/coalitions/resource ledger | BUILD |
| Generic LLM/VLM engines | INTEGRATE; local option |
| Navigation/SLAM/motion control | INTEGRATE first; develop only if evidence warrants |
| Fleet management | INTEGRATE mature backend; retain independent fallback/basic capability |
| OEM farm machines | BUY/PARTNER/INTEGRATE |
| Reference UGV/robot | BUILD or adapt a platform with accessible control |
| Dairy/poultry specialist automation | INTEGRATE |
| General fruit-picking robots/humanoids | DEFER |
| Full tractor/UAV manufacture | DEFER absent separate business/research case |

## 19. أول إثبات عملي — Vertical Slice

نموذج أول قابل للتحقق لا يحتاج مزرعة كاملة:

- Edge computer and local network.
- One real sensor with documented protocol and calibration data.
- One real UGV/AMR or reference robot with documented mission/skill interface; simulator may be a test double only.
- One human operator and one supervisor.
- FarmWeave Core/Blackboard/Mission State.
- Sensor Connect + Robot Connect.
- Agent Gateway (initially a test external agent endpoint).
- Model Gateway (one local or external provider, replaceable).
- Safety boundary and stop process.
- Scenario: sensor triggers inspection proposal; an agent interprets data; planner proposes a robot inspection or human inspection; operator approves; adapter dispatches; ACK/telemetry/evidence are recorded; result is verified.

بعد نجاحه، أضف modality ثانية (مثلاً UAV compatible or tractor task data) لإثبات heterogeneous coordination. لا تدّع multi-robot physical validation إن كانت الأصول الحقيقية في الاختبار أقل.

## 20. خطة التنفيذ

1. Repo, CI, license, contribution/security policies, docs.
2. Canonical domain model and typed contracts.
3. Mission lifecycle/event journal/audit.
4. Sensor Connect first real driver.
5. Robot Connect first real robot driver.
6. Agent Gateway + external agent stub/A2A or REST adapter.
7. Model Gateway + local and external model provider.
8. Operator UI/approval/incident workflow.
9. Offline and recovery tests.
10. Second robot modality/cross-domain demo.
11. Agricultural Domain Pack and validation with agronomist.
12. Livestock/poultry packs only with specialist access and data.

ابدأ Modular Monolith modularly structured; split into services only for real deployment, scaling, isolation, or ownership reasons.

## 21. التقييم العلمي والتقني

Baselines:
- manual/static workflow;
- deterministic scheduler/CP-SAT;
- standard MRTA/auction baseline;
- fleet manager native capability;
- agentic planner without evidence gate;
- FarmWeave complete system.

Metrics:
- mission completion and deadline success;
- task allocation quality and makespan;
- resource utilization and idle time;
- replanning latency;
- successful interruption/resume/recovery;
- stale/conflicting observation detection;
- command/ACK/execution/outcome consistency;
- number of unsafe proposals blocked;
- human workload, approval latency and trust/comprehension;
- device/provider substitution time and regression pass rate;
- agricultural outcome (crop quality/yield, water, input use, damage) where valid;
- operating cost/TCO and uptime.

Separate Simulation, SIL, HIL, lab robot, farm pilot, and commercial production evidence.

## 22. العلاقة الأكاديمية وUESTC

FarmWeave product scope أوسع من رسالة دكتوراه. المقترح الأكاديمي يجب أن ينتقي مساهمة قابلة للاختبار مثل capability/evidence-aware orchestration عبر heterogenous robots and external agents under partial interoperability and intermittent connectivity. يجب مقارنة prior-art full text؛ لا ندعي الجِدّة في Blackboard أو MRTA أو LLM agent أو UAV-UGV أو HRI منفردة.

تظهر الملفات الأصلية تقاطعات مبدئية مع Li Fusheng (UAV/AI/control/sensing) وGong Dawei (AGV/robotics/control/UAV swarms) ومجموعات UESTC في التعاون والذكاء الموزع. هذا لا يثبت توفر منصة زراعية أو الإشراف المشترك أو قبول الموضوع. يلزم التواصل والتحقق وشريك Agronomy/Veterinary/Farm.

## 23. المخاطر الرئيسية

- Universal plug-and-play claim.
- OEM interface closure/change/terms.
- Stale/missing/conflicting observations.
- Duplicate or unknown physical command effects.
- external model/agent hallucination or tool abuse.
- network/cloud failure.
- safety, chemical, animal welfare and biosecurity failures.
- licensing/IP/data ownership.
- too many microservices/agents too early.
- research novelty overclaim.
- pilot cost and lack of farm access.

يعالج كل خطر في `06_GOVERNANCE/RISK_REGISTER_AND_OPEN_ITEMS_AR.md`.

## 24. القرارات التي لا تتغير دون ADR

- FarmWeave builds the integration fabric/core.
- Robot Connect, Sensor Connect, Agent Gateway, Model Gateway are separate concepts and APIs.
- MCP is not A2A; neither is motion control.
- native safety remains outside LLM authority.
- adapter-specific capability; no assumed universal API.
- mission state/evidence are owned by FarmWeave.
- customers may choose Native, Hybrid, or Orchestration-only.
- product breadth does not imply thesis breadth.

## 25. الخلاصة

FarmWeave منظومة Multi-Agent Robotics وليست مجرد برنامج إدارة مزرعة. ميزتها أن نبني نحن طبقات الالتقاء والتنظيم والحالة والأدلة والحوكمة، مع قدرة حقيقية على إدخال منتجات FarmWeave أو منتجات الآخرين، نماذجنا أو نماذجهم، ووكلائنا أو وكلاء المنافسين متى كانت الواجهات موثقة وآمنة. الاستقلالية ليست تحكماً مركزياً بكل شيء؛ إنها استقلالية طبقية وقابلة للاختيار والاستبدال والتشغيل المحلي، مع بقاء الإنسان والأنظمة الأصلية للسلامة في المكان الصحيح.

**حالة المشروع عند إغلاق الاستكشاف:** الرؤية والقرارات المعمارية وخطة البناء محددة؛ لم يبدأ التنفيذ البرمجي بعد. المحادثة التالية هي جلسة بناء واختبار، لا جلسة استكشاف جديدة.
