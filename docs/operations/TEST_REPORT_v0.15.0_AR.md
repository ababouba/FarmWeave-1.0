# تقرير اختبارات FarmWeave v0.15.0

## النتيجة

- Python: **305 اختبارات ناجحة** عبر أربع مجموعات معزولة.
- JavaScript: **72 اختبار واجهة ناجحاً**.
- Python compilation: ناجح (`compileall` على app/tests/tools).
- Local guest DEMO end-to-end: ناجح.

لم تتضمن الاختبارات مفاتيح مزودين حقيقية أو خدمة NEXUS حية أو جهازاً مادياً.

## مجموعات Python المنفذة

1. Database/config/agent orchestration: **86** اختباراً.
2. Model providers, routing and credentials: **55** اختباراً.
3. Sensors, robots, state and maintenance: **46** اختباراً.
4. Authentication, HTTP, contracts and services: **118** اختباراً.

الإجمالي: 86 + 55 + 46 + 118 = **305**.

شغلت كل مجموعة في عملية Python منفصلة لتقليل تداخل خوادم HTTP المحلية التي تنشئها بعض اختبارات التكامل. أوامر إعادة التشغيل من جذر المشروع:

```bash
python -m compileall -q app tests
python -m unittest tests.test_database_migrations tests.test_backup tests.test_settings_env tests.test_cli_support tests.test_agent_collaboration tests.test_agent_chat tests.test_agent_chat_http tests.test_agent_rest tests.test_multi_agent tests.test_nexus_bridge -q
python -m unittest tests.test_model_catalog tests.test_model_gateway_structured tests.test_model_generation tests.test_model_probe tests.test_chat_provider_payloads tests.test_provider_credentials_http tests.test_provider_vault -q
python -m unittest tests.test_sensor_registry tests.test_robot_registry tests.test_robot_reliability tests.test_robot_dispatch_validation tests.test_state_machine tests.test_maintenance_worker -q
python -m unittest tests.test_auth_rbac tests.test_demo_mode tests.test_http_smoke tests.test_services tests.test_contract_schemas tests.test_wsgi_lazy -q
node --test tests/frontend-smoke.mjs
python tools/verify_local_demo.py
```

## نطاق v0.15.0 المغطى

- JSON planner allowlist، mandatory evidence/safety roles، deterministic fallback.
- جولة إعادة تخطيط واحدة، رفض الدور المجهول وتكرار الاختصاص، الحد الأعلى خمسة تخصصات.
- ميزانية محاولات نموذج آمنة تحت التوازي.
- مسارات نموذج خاصة بالأدوار ووراثة/إعادة ضبط/تدقيق، وصلاحيات Supervisor.
- القاطع العام `FARMW_AGENT_LLM_ENABLED` يمنع جميع استدعاءات FarmWeave عند إيقافه، وتعرض معاينة الخطة الحالة الحتمية دون أي استدعاء أو استهلاك للميزانية.
- preview بلا استدلال، إشعار الواجهة بالتكلفة والحدود والتوازي وإعادة التخطيط.
- ترحيل v15 والحفاظ على بيانات الإصدارات السابقة.
- حماية DEMO، مسارات الأجهزة، تسجيل الدخول، حفظ المحادثات والذاكرة، NEXUS advisory boundary.
- اختبارات واجهة متعددة اللغات تشمل عرض مسارات النماذج لكل دور.

## اختبار DEMO الكامل

`tools/verify_local_demo.py` يشغل خادماً منفصلاً على loopback مع قاعدة مؤقتة، ثم يتحقق من إنشاء جلسة Guest DEMO، وإنشاء ملاحظة محاكاة، وتشغيل DAG المحلي ذي عشر خطوات، وحفظ سجل الأحداث، والموافقة على مهمة محاكاة وإرسالها إلى المحاكي، وتسلسل `RUNNING` ثم `COMPLETED`، ومنع Heartbeat خارجي للضيف، وتسجيل الخروج. لا يلمس قاعدة بيانات المستخدم ولا يتصل بجهاز حقيقي.

## ما لم يتم اختباره

- استدلال حي بمفتاح OpenAI/Claude/Gemini/Qwen أو بقية المزودين.
- جودة الخطة في المزارع الفعلية أو مقارنة أداء نماذج متعددة بحسابات حقيقية.
- خدمة NEXUS خارجية حية.
- تفاعل Chromium بصري آلي على Windows.
- تكامل مستشعر/روبوت مادي أو إيقاف طوارئ فعلي.

اختبارات HTTP للمزودين تستخدم مقلدات/fixtures، وتثبت صيغة الطلبات وحدودها، لا نجاح الحساب الخارجي.
