# تقرير الاختبارات — FarmWeave v0.14.0

## نطاق التحقق

يغطي التقرير التوجيه الحتمي للفريق، صلاحيات FarmToolBroker، ملكية الذاكرة، مسارات المحادثة، الصور، تشغيل NEXUS الاستشاري، استعادة التشغيل المنقطع، ترحيل SQLite v14، واجهة Agent Studio، وإبقاء بوابات موافقة المهمات والتحكم المادي منفصلة.

## مجموعة الاختبارات

- Python: 301 اختباراً تم جمعها في pytest.
- JavaScript: اختبارات frontend smoke منفصلة عبر Node test runner.
- المجموعات الجديدة تركز على team planner، memory ownership، read-only tools، NEXUS bridge، integrity checks للمرفقات، وفشل/استعادة التشغيل.

## أوامر مجموعات الاختبار

شُغّلت كل مجموعة في عملية pytest مستقلة. يمكن إعادة تنفيذها من جذر المشروع:

```bash
python -m pytest -q tests/test_agent_chat.py tests/test_agent_chat_http.py tests/test_agent_collaboration.py tests/test_agent_rest.py tests/test_auth_rbac.py tests/test_backup.py tests/test_chat_provider_payloads.py tests/test_cli_support.py tests/test_contract_schemas.py tests/test_database_migrations.py
python -m pytest -q tests/test_demo_mode.py tests/test_http_smoke.py tests/test_maintenance_worker.py tests/test_model_catalog.py tests/test_model_gateway_structured.py tests/test_model_generation.py tests/test_model_probe.py tests/test_multi_agent.py tests/test_nexus_bridge.py tests/test_provider_credentials_http.py
python -m pytest -q tests/test_provider_vault.py tests/test_robot_dispatch_validation.py tests/test_robot_registry.py tests/test_robot_reliability.py tests/test_sensor_registry.py tests/test_services.py tests/test_settings_env.py tests/test_state_machine.py tests/test_wsgi_lazy.py
node --test tests/frontend-smoke.mjs
python -m compileall -q app tests
python tools/verify_local_demo.py
```

## النتائج المنفذة النهائية

| المجموعة | الاختبارات | الفحوص الفرعية | النتيجة |
|---|---:|---:|---|
| الوكلاء، المحادثة، المصادقة، النسخ الاحتياطي، المخططات والترحيل | 88 | 18 | PASS |
| DEMO، HTTP، الصيانة، مزودات النماذج، NEXUS وبيانات الاعتماد | 105 | 58 | PASS |
| خزنة المفاتيح، الروبوتات، الحساسات، الخدمات، الإعدادات وحالة المهام | 108 | 4 | PASS |
| **إجمالي Python** | **301** | **80** | **PASS** |
| Frontend smoke (Node test runner) | 70 | — | PASS |
| Python compileall | — | — | PASS |
| Local DEMO end-to-end | — | — | PASS |

شُغّلت اختبارات Python في ثلاث عمليات pytest مستقلة لتجنب تداخل خوادم HTTP المحلية بين مجموعات الاختبارات. كل الاختبارات المجمعة شُغّلت، لا مجرد جمعها. اختبار DEMO استخدم قاعدة بيانات مؤقتة ولم يتصل بجهاز حقيقي.

## ما لم يختبر

- مفاتيح مزودين حقيقية أو أي طلب قد يحتسب مالياً.
- اتصال NEXUS الحي بخدمة المستخدم أو استدلال نماذجه.
- متصفح مرئي آلي كامل.
- روبوت أو مستشعر أو مزرعة فعلية.
- إجراءات تحكم أو إيقاف طوارئ مادي.
