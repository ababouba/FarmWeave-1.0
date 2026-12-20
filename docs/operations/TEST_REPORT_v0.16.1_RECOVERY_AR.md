# تقرير التحقق والاختبار — FarmWeave 0.16.1-recovery

**التاريخ:** 18 ديسمبر 2026  
**مجلد العمل:** نسخة مستخرجة ومعدلة من FarmWeave v0.15.0  
**الحالة:** اجتازت الاختبارات المدرجة أدناه؛ لا تعني ذلك قبولاً ميدانياً أو جاهزية إنتاجية.

## 1. اختبارات Python

شُغلت ملفات الاختبار الثلاثون/واحد والثلاثون حسب مجموعات المجال التالية (عددها 31 ملف `test_*.py`) في ثلاث دفعات مستقلة لتجنب مشكلة timeout ظهرت عند تشغيل المجموعة كلها في عملية واحدة:

| الدفعة | النطاق | الاختبارات | subtests |
|---|---|---:|---:|
| 1 | agent chat/collaboration, NEXUS bridge, RBAC, Model Gateway | 113 | 41 |
| 2 | robot dispatch/registry/reliability, sensor registry, services, state machine, maintenance | 104 | 9 |
| 3 | backup, CLI, schemas/migrations, demo, evidence ledger, HTTP, providers, settings, WSGI | 115 | 30 |
| **الإجمالي** | **كل ملفات Python الاختبارية المرفقة** | **332** | **80** |

النتيجة: **332 passed, 0 failed; 80 subtests passed.**

الأوامر المنفذة:

```bash
pytest -q tests/test_agent_chat.py tests/test_agent_chat_http.py tests/test_agent_collaboration.py tests/test_agent_rest.py tests/test_multi_agent.py tests/test_nexus_bridge.py tests/test_auth_rbac.py tests/test_chat_provider_payloads.py tests/test_model_catalog.py tests/test_model_gateway_structured.py

pytest -q tests/test_robot_dispatch_validation.py tests/test_robot_registry.py tests/test_robot_reliability.py tests/test_sensor_registry.py tests/test_services.py tests/test_state_machine.py tests/test_maintenance_worker.py

pytest -q tests/test_backup.py tests/test_cli_support.py tests/test_contract_schemas.py tests/test_database_migrations.py tests/test_demo_mode.py tests/test_evidence_ledger.py tests/test_evidence_ledger_http.py tests/test_http_smoke.py tests/test_provider_credentials_http.py tests/test_provider_vault.py tests/test_model_generation.py tests/test_model_probe.py tests/test_settings_env.py tests/test_wsgi_lazy.py
```

## 2. الواجهة واللغة

```bash
node tests/frontend-smoke.mjs
find web/js -maxdepth 1 -type f -name '*.js' -print0 | xargs -0 -n1 node --check
```

النتيجة: **75 frontend smoke tests passed, 0 failed**، وكل ملفات JavaScript في `web/js` اجتازت فحص syntax. تشمل الاختبارات صفحة Evidence Ledger، عناوين الصفحات، إصدار البناء المعروض، القيود الظاهرة لحساب DEMO، ووجود الترجمات الإنجليزية/الصينية المبسطة/العربية.

هذه اختبارات DOM/render على مستوى Node وليست اختباراً آلياً عبر متصفح Chromium حقيقي.

## 3. الترجمة البرمجية وEnd-to-End المحلي

```bash
python -m compileall -q app tools run.py
python tools/verify_local_demo.py
```

النتيجة:

- Python compilation: PASS.
- Local demo verification: PASS.
- تحقّق الاختبار الطرفي من صفحة الدخول وتجاوز الضيف، جلسة Demo وCSRF، قراءة محاكاة، اقتراح الوكيل، الموافقة، الإرسال إلى المحاكي، DAG من عشر خطوات، أحداث `RUNNING → COMPLETED`، منع heartbeat خارجي للضيف، وإلغاء الجلسة عند الخروج.
- استخدمت قاعدة بيانات مؤقتة؛ لم تُلمس قاعدة بيانات المستخدم ولم يتصل الاختبار بجهاز حقيقي.

## 4. NEXUS في الأرشيف

NEXUS v0.1.2 مشروع منفصل. أُعيد تشغيل `npm test` على المصدر وأعطى **14/14**. صُححت وثيقة `docs/VERIFICATION.md` لتطابق إصدار الحزمة ونتيجة الاختبار، كما صُحح رقم الإصدار الظاهر في A2A discovery card من 0.1.1 إلى 0.1.2. لم يجر full build أو typecheck.

لم يثبت تشغيل `npm install`, `npm run check`, `npm run build`, PostgreSQL حي أو استدلال Groq حي ضمن بيئة الفحص الحالية. لم يكن `package-lock.json` ولا initial Drizzle migration متاحاً في الحزمة. NEXUS يملك بطاقة A2A preview غير موقعة وmanifest أدوات مستوحى من MCP، لكنه لا يعلن اكتمال A2A task lifecycle أو توافق MCP wire-level.

## 5. غير مختبر / لا يجوز الادعاء بأنه ناجح

- تشغيل متصفح Chromium والتحقق من تفاعلات المستخدم end-to-end.
- أي مفتاح API حي أو جودة/تكلفة/زمن مزود نموذج حقيقي.
- اتصال حقيقي بـNEXUS منشور أو قاعدة PostgreSQL.
- ROS 2 أو MAVLink أو VDA 5050 أو ISOBUS أو OEM driver مادي.
- مستشعر مادي مع معايرة معتمدة.
- UGV/AMR أو درون أو ذراع فعلي.
- E-stop مادي أو Safety PLC أو تحليل سلامة وظيفية.
- اختبار offline edge/site deployment أو تعدد المواقع والمستأجرين.
- اختبار اختراق أو تدقيق أمني مستقل.

## 6. ملاحظة عن الاختبار الشامل

حدث timeout في تشغيل pytest الشامل كعملية واحدة، دون ظهور فشل اختبار محدد. شُغلت ملفات الاختبار كلها ضمن ثلاث دفعات مستقلة ونجحت. لذلك نسجل النجاح وفق نتائج الدفعات، ولا ندعي نجاح أمر شامل واحد لم يكتمل.

## 7. قرار الاختبار

**النسخة صالحة لتجربة محلية برمجية ومراجعة سجل الأدلة. غير مقبولة كـMVP ميداني وغير مصنفة production-ready.** الانتقال إلى تجربة ميدانية يتطلب تكامل جهاز محدد واختبارات سلامة وتشغيل فعلية.
