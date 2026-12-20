# تقرير التحقق النهائي — FarmWeave v0.15.0

## حالة الحزمة

- الإصدار داخل `VERSION`: `0.15.0`.
- عدد الملفات في الحزمة: **256** بعد إضافة هذا التقرير وملف Manifest.
- ZIP وTAR.GZ مبنيان من شجرة إصدار واحدة، ومحتوى كل ملف داخلهما متطابق.
- ملف `PACKAGE_MANIFEST.sha256` يتحقق من SHA-256 لكل ملفات الحزمة باستثناء ملف Manifest نفسه.
- لا تتضمن الحزمة `.env` أو مفاتيح API أو قواعد بيانات مستخدم أو مرفقات/صور محادثة محلية.

## الاختبارات من ZIP النهائي بعد فك الضغط

| المجموعة | الاختبارات | النتيجة |
|---|---:|---|
| Database/config/agent orchestration | 86 | PASS |
| Model providers, routing and credentials | 55 | PASS |
| Sensors, robots, state and maintenance | 46 | PASS |
| Authentication, HTTP, contracts and services | 118 | PASS |
| **Python total** | **305** | **PASS** |
| JavaScript frontend | **72** | **PASS** |
| Python compilation (`compileall`) | — | PASS |
| Local DEMO end-to-end | — | PASS |
| JavaScript syntax checks | — | PASS |
| ZIP/TAR content comparison + SHA-256 manifest | — | PASS |

تم تشغيل مجموعات Python في عمليات منفصلة؛ بعض اختبارات التكامل تشغّل خوادم WSGI محلية، وقد يؤدي جمع جميع الوحدات في عملية واحدة إلى تداخل حالة الخادم/المنافذ.

## تحقق v0.15.0 المحدد

- LLM planner محكوم بقائمة الأدوار في الكود.
- `evidence_analyst` و`safety_reviewer` إلزاميان في الخطة النموذجية.
- جولة إعادة تخطيط واحدة فقط، وإضافة 0–2 متخصصين، بحد أقصى خمسة إجمالاً.
- مسارات provider/model مستقلة لكل دور، مع الوراثة من `agents` والتحديث/الإعادة/التدقيق.
- حد متزامن لمحاولات استدعاء نماذج FarmWeave.
- `FARMW_AGENT_LLM_ENABLED=0` يمنع كل استدلال FarmWeave، حتى إذا كانت المفاتيح والمسارات مهيأة.
- المعاينة لا تستدعي نموذجاً ولا تستهلك ميزانية.
- عند فشل الخطة أو رد JSON غير صالح، يعود النظام إلى المسار الحتمي/لا يضيف تخصصات متابعة.
- صلاحيات DEMO وTool Broker للقراءة فقط وحدود NEXUS لم تتغير.

## بصمات SHA-256

تُرفق بصمات ZIP وTAR.GZ في ملفي `.sha256` بجانب الحزمة. كما يوجد `FarmWeave_v0.15.0_PACKAGE_MANIFEST.sha256` بجانب التنزيل، ونسخة منه داخل جذر المشروع.

## حدود الإثبات

لم تُستخدم مفاتيح مزودين حقيقية، ولم يُجر استدلال حي على OpenAI أو Claude أو Gemini أو أي مزود آخر. اختبارات الموائمات تستخدم fixtures/HTTP fakes وتثبت تنسيق البيانات والحدود فقط.

لم تُختبر خدمة NEXUS خارجية حية، ولا أداء التخطيط في benchmark زراعي ميداني ممثل، ولا Chromium click-through على Windows، ولا مستشعر أو روبوت مادي أو E-stop مستقل. نجاح DEMO دليل على Vertical Slice محاكى محلي، وليس قبول Physical MVP.
