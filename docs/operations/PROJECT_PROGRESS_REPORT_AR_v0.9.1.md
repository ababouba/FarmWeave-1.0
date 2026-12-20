# تقرير تقدم FarmWeave — v0.9.1

**تاريخ التقرير:** 17 ديسمبر 2026  
**الإصدار:** 0.9.1  
**القرار:** الاستمرار في سلسلة 0.9.x؛ لا انتقال إلى 1.0.0 قبل قبول MVP بنسبة 100% وفق الـBlueprint والاختبار الميداني.

## 1. خلاصة تنفيذية

وصل البرنامج إلى نواة محلية متماسكة: Browser UI بثلاث لغات، Python WSGI API، SQLite وترقيات، تدفق ملاحظة/اقتراح/موافقة/مهمة، بوابات Sensor/Robot/Agent/Model، محاكاة غير متزامنة، سجل أحداث وتدقيق، مراقبة مهل واستعادة، نسخ احتياطي واستعادة، اختبار مزود النماذج، وكيل REST اختباري، وحاجز Software Dispatch Inhibit.

لكن معيار الـMVP في `MASTER_BLUEPRINT_v3.0_AR.md` يتطلب مستشعراً حقيقياً وUGV/AMR حقيقياً وقياس ACK/Telemetry/Evidence في بيئة محلية ميدانية مع حدود توقف وسلامة. هذه الشروط لا تتحقق في المحاكي؛ كما لم يحدد المستخدم حتى الآن طراز مستشعر أو روبوت أو Firmware/SDK يمكن كتابة Driver موثق له. لذلك **لا أصف MVP بأنه 100%**.

## 2. ما أُنجز في v0.9.1 تحديداً

### A. Backup / Restore

- نسخة متناسقة باستخدام SQLite Online Backup API، حتى مع WAL.
- Manifest يتضمن SHA-256، حجم الملف، إصدار المخطط، integrity_check وforeign_key_check.
- أوامر create/verify/restore مع سياسة retention.
- الاستعادة تتحقق قبل الاستبدال، وتحفظ نسخة رجوع، وترقي المخطط القديم على ملف مؤقت، ثم تستبدل ذرياً.
- توثيق صريح أن الاستعادة تحتاج إيقاف الخادم، وأن النسخ محلية وغير مشفرة وغير منسوخة خارج الجهاز تلقائياً.

### B. Model Provider Connectivity Probe

- OpenAI-compatible: طلب GET إلى `/models`.
- Ollama: طلب GET إلى `/api/tags`.
- لا يتم إرسال prompt أو observation في الفحص.
- رفض HTTP البعيد غير المشفر، وعدم اتباع redirects، وحدود timeout/response.
- لا تعاد API keys في نتيجة الفحص أو سجل التدقيق.
- لا يُعد نجاح Probe دليلاً على جودة inference أو صحة قرار زراعي.

### C. External REST Test Agent

- عميل REST اختباري منفصل عن سجل المرشحين.
- الوكيل المحلي التجريبي مربوط بـ127.0.0.1 فقط.
- الوكيل البعيد يتطلب HTTPS ومضيفاً في allowlist وBearer token على الخادم.
- استجابة مغلقة الحقول: NO_ACTION أو PROPOSE_INSPECTION لمهارة inspect_zone فقط.
- رفض command/approval/dispatch fields.
- نجاح الاتصال لا يحول المرشح إلى trusted أو connected؛ النتيجة ADVISORY_ONLY.

### D. Software Dispatch Inhibit

- جدول SQLite دائم `site_control_state` (Schema v9).
- صفحة Safety & Stop Control باللغات الثلاث.
- تفعيل/رفع يتطلب سبباً 6–500 حرف ويُسجل في Audit Trail.
- يمنع الحاجز حجوزات الأوامر الجديدة، ويظهر كفحص رقم 15 في Mission Preflight.
- يعاد التحقق من الحالة داخل معاملة إنشاء الأمر.
- هذا ليس E-stop مادياً، ولا يوقف أمراً قبلته جهة خارجية، ولا يفصل طاقة محرك.

### E. النسخ/الإصدارات/التوثيق

- إصدار 0.9.1 في VERSION وpyproject وواجهة التشغيل.
- Schema v9 مع ترقية قواعد v1–v8، واختبار v8→v9 مخصص.
- مخططات JSON جديدة، runbooks عربية، Release Notes، README، Changelog، وهذه المصفوفة.

## 3. الاختبارات التي اجتازت في شجرة العمل

| حزمة | النتيجة |
|---|---:|
| Python unittest | 150/150 — دون ResourceWarning بعد إغلاق اتصالات الاختبار |
| Node.js frontend smoke | 32/32 |
| Python compileall | PASS |
| JavaScript syntax checks | PASS |
| JSON / JSON Schema parse | 16/16 files PASS |
| خادم منفصل واختبار HTTP | PASS على نسخة الإصدار المستخرجة |
| Safety API enable/status/release | PASS عبر HTTP |
| Backup CLI create/verify/restore/rollback | PASS على قاعدة اختبار مؤقتة بعد استخراج ZIP |
| فحص بصري آلي Chromium | غير مكتمل في بيئة البناء |

الاختبارات تشمل Backup tamper detection/restore/rollback/migration، OpenAI/Ollama probes محلياً، REST test-agent العقدي والرفض الأمني، Software Dispatch Inhibit وAudit/Restart/HTTP، UI واللغات الثلاث، ومسارات الإصدارات السابقة. كما شُغّل الخادم من مجلد الإصدار المستخرج كعملية مستقلة على قاعدة SQLite مؤقتة؛ اجتازت `/api/health` وSafety GET/POST/release والصفحة الرئيسية. ثم نُفذت Backup CLI create/verify/restore/rollback: أُخذت نسخة، عُدلت حالة Software Dispatch Inhibit بعد النسخ، ثم استُعيدت النسخة وتأكد رجوع القيمة السابقة مع بقاء نسخة rollback ومخطط v9. أُغلقت اتصالات SQLite في اختبارات النسخ والاستعادة، وأعيد تشغيل Python suite مع `-W error::ResourceWarning` دون تحذيرات موارد.

## 4. حساب نسبة التقدم

هذه نسبة تقدير هندسي موزون لمتطلبات أول Vertical Slice في الـBlueprint، لا نسبة عدد الملفات أو الاختبارات.

| المجال | الوزن من المشروع | الإنجاز المقدر داخل المجال | مساهمة الإنجاز |
|---|---:|---:|---:|
| Edge / Core / Browser / API / DB | 10% | 90% | 9.0% |
| مستشعر حقيقي + Protocol + Calibration | 15% | 15% | 2.25% |
| UGV/AMR حقيقي + Driver/Task Interface | 20% | 10% | 2.0% |
| Agent Gateway خارجي | 10% | 70% | 7.0% |
| Model Gateway بمزود قابل للاختبار | 10% | 55% | 5.5% |
| Mission lifecycle + human approval + evidence | 15% | 90% | 13.5% |
| Safety boundary / stop process | 10% | 45% | 4.5% |
| Backup / recovery / offline operation | 10% | 80% | 8.0% |
| **الإجمالي** | **100%** | — | **51.75% ≈ 52%** |

**نسبة التقدم الحالية نحو MVP المادي: 52%.** لا تعني 52% من الشيفرة؛ إنها تقدير إنجاز شروط الـVertical Slice الموزونة. ويمكن أن تتغير الأوزان بعد تحديد الأجهزة والـsite architecture.

## 5. ما لم يُنجز بعد — حواجز MVP

1. اختيار مستشعر حقيقي وتحديد طراز/مخرج/بروتوكول/SDK/Calibration ثم تنفيذ Driver وقراءة مستقرة واختبار انقطاع.
2. اختيار UGV/AMR حقيقي وتحديد Firmware وواجهة المهام والـSDK ووسائل إيقاف الجهاز؛ ثم تنفيذ Adapter أولي محدود القراءة/المهمات دون كتابة حركة غير آمنة.
3. هوية موثقة للجهاز والجسر، لا مجرد تطابق الاسم أو external heartbeat.
4. تشغيل نموذج فعلي محلي أو خارجي والتحقق منه ببيئة المستخدم (لم تُستخدم بيانات اعتماد حقيقية في اختبار هذا الإصدار).
5. وكيل خارجي ذي هوية/مصادقة قابلة للتحقق؛ وكيل Loopback الحالي اختبار عقد فقط.
6. مشرف منفصل عن المشغّل، RBAC/Authentication وإدارة أسرار إنتاجية.
7. Safety Review مع جهة الجهاز، وE-stop/دوائر/PLC مستقلة وإجراء تدخل بشري؛ software inhibit لا يكفي.
8. اختبار ميداني كامل: Sensor → Agent/Model → proposal → human approval → Robot Adapter → ACK/telemetry → evidence → independently verified result.
9. Edge computer/شبكة محلية فعلية، واختبار Offline/Recovery في الموقع.
10. توثيق Field Pilot وقياسات موثوقة ومراجعة مخاطر وتشغيل.

## 6. ما هو خارج MVP الأول أو مؤجل

- تكاملات متعددة الشركات/كل أنواع الروبوتات، وتعدد الوكلاء A2A/MCP/Federation الكامل.
- Event Broker موزع، Edge/Cloud fleet scheduler، GIS وfleet coordination متقدم.
- وحدات زراعية/دومينات أخرى ودعم محاصيل ومواشي متعددة.
- نشر إنتاجي عام/متعدد العملاء وSaaS.

هذه لا ينبغي أن تُستخدم لتضخيم نسبة MVP؛ الأولوية لنجاح Vertical Slice حقيقي واحد.

## 7. بوابة قرار v1.0

لا يصدر v1.0 إلا بعد: (أ) تحديد جهاز المستشعر والروبوت وتوثيق توافقهما، (ب) تنفيذ Drivers مثبتة باختبارات على الأجهزة، (ج) نجاح السيناريو الميداني من طرف إلى طرف، (د) تحقق معايير التوقف والسلامة مع الأجهزة، (هـ) المصادقة والأدوار والأسرار الأساسية، (و) اكتمال اختبار الاستعادة/الانقطاع/الاستئناف وتوقيع تقرير قبول. حتى ذلك الحين تبقى الإصدارات في 0.9.x.
