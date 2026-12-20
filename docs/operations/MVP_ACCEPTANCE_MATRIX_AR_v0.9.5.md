# مصفوفة قبول MVP — FarmWeave v0.9.5

**التاريخ:** 17 ديسمبر 2026  
**قاعدة البيانات:** SQLite schema v10  
**قرار الإصدار:** مقبول للتقييم المحلي بالمحاكي فقط؛ غير مقبول كـPhysical MVP.

## معيار القبول المرجعي

المرجع هو `MASTER_BLUEPRINT_v3.0_AR.md`، وبالأخص أول Vertical Slice ميداني. يتطلب ذلك مستشعراً حقيقياً موثقاً، وUGV/AMR حقيقياً بواجهة مهمة معلومة، وEdge وشبكة محلية، وهوية أجهزة/جسور، وحدود سلامة مستقلة، ومشغلاً ومشرفاً، ثم تدفقاً ميدانياً قابلاً للتحقق من القراءة إلى تنفيذ المهمة وإثبات النتيجة.

## الحالة الحالية

| البوابة | الموجود فعلياً في v0.9.5 | ما لا يثبته / المتبقي | الحكم |
|---|---|---|---|
| Browser / Core / API / DB | تطبيق محلي، واجهة بثلاث لغات، WSGI وSQLite، دورة محاكاة HTTP | لا نشر متعدد الأجهزة أو Edge | مكتمل محلياً فقط |
| Local identity | Operator/Supervisor وRBAC وCSRF وجلسة DEMO محدودة | ليس IAM إنتاجياً ولا TLS/MFA/SSO | مكتمل محلياً فقط |
| Sensor Adapter software contract | `SensorAdapter`, `SensorHealthSnapshot`, `SensorAdapterRegistry` وفحص توافق | لا Driver مادي، لا اتصال نقل، لا هوية جهاز أو معايرة موثقة | أساس برمجي جزئي |
| Sensor simulator | محاكي رطوبة تربة مسجل صراحة، توافق افتراضي 9/9 | النتيجة تخص المحاكي فقط؛ لا تثبت دقة أو معايرة أو جهازاً | مكتمل للمحاكاة فقط |
| Sensor REST ingress | استقبال REST/JSON موحد لبيانات خارجية مع تحقق بنيوي وIdempotency | المصدر يبقى `EXTERNAL_REPORTED`؛ لا مصادقة جهاز أو Bridge | جزئي |
| Physical sensor | لا يوجد جهاز/طراز/Firmware أو Driver ميداني تم اختباره | يلزم تحديد جهاز حقيقي ووثائقه ووسيلة الوصول والمعايرة | غير مقبول |
| Robot Connect | سجل مرشحين، عقد `RobotAdapter`، اختبارات توافق، Heartbeat مُبلغ به، ومحاكي UGV | لا Driver/OEM فعلي ولا اتصال موثق بعتاد حقيقي | جزئي |
| Agent Gateway | وكيل فحص داخلي حتمي واحد وعميل REST خارجي استشاري اختياري | لا Multi-Agent coordination فعلي، ولا A2A/MCP إنتاجي | جزئي |
| Model Gateway | Mock افتراضي وموائمات OpenAI-compatible/Ollama وفحوص وصول | لم يثبت استدلال حي ناجح ضمن اختبار هذا الإصدار | جزئي |
| Multi-Agent orchestration | مخطط معماري وسجلات Agent وMission في المسار المحدود | لا مخطط مهام متعدد الوكلاء، ولا coalition/resource allocation/coordination مكتمل | غير مكتمل كقدرة منتج |
| Mission lifecycle | Observation → Proposal → Approval → Dispatch → Events → Evidence | الدورة مثبتة بالمحاكي لا في الحقل | مكتمل للمحاكاة فقط |
| Safety | موافقة بشرية وPreflight وSoftware Dispatch Inhibit | ليس E-stop مادياً ولا Safety PLC ولا HIL | جزئي محلياً؛ غير مقبول ميدانياً |
| Device / bridge identity | لا يوجد إثبات تشفيري لهوية جهاز/جسر | شهادات أو مفاتيح M2M وسياسة تدوير/إبطال | غير مكتمل |
| Edge / network resilience | تشغيل localhost وقاعدة محلية واستعادة برمجية | لا Edge target أو اختبار انقطاع/رجوع في شبكة مزرعة | غير مكتمل |
| Field pilot / agronomic result | لم ينفذ | يلزم موقع، عتاد، بروتوكول تجربة، ونتيجة مستقلة | غير مكتمل |

## تفسير Sensor Adapter conformance

في صفحة Settings يعرض التطبيق حالة `PASS (9/9)` للمحاكي المدمج. الفحوص تغطي الهوية البرمجية وربط الأصل والكميات المعلنة ووجود دوال القراءة ولقطة الحالة والزمن وفئة الدليل. الفحص الافتراضي لا يطلب عينة قراءة. الاختبار الاختياري `probe_read=True` يفحص ObservationEnvelope الناتج، لكنه لا يثبت اتصالاً مادياً أو دقة القياس أو معايرة المستشعر.

## قرار القبول

**LOCAL SIMULATOR EVALUATION: ACCEPTED.**

**PHYSICAL MVP: NOT ACCEPTED.** لا يوجد مستشعر فعلي أو روبوت فعلي مثبت ومختبر، ولا هوية جهاز ميدانية أو Edge أو اختبار Safety/HIL أو Field Pilot. هذا الإصدار لا يغير قرار القبول الميداني.

لا نستخدم نسبة تقدم كلية في هذا التقرير؛ لأن الأوزان السابقة والتقديرات الجزئية ليست معايرة مستقلة، وقد توحي بدقة لا يثبتها دليل التنفيذ. نعتمد حالة كل بوابة وما يثبتها بدلاً من رقم تجميعي.
