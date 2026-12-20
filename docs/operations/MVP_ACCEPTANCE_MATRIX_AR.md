# مصفوفة قبول MVP — FarmWeave v0.9.3

## المعيار المرجعي

تعتمد هذه المصفوفة على `docs/architecture/MASTER_BLUEPRINT_v3.0_AR.md`، خصوصاً القسم 19 «أول إثبات عملي — Vertical Slice». المطلوب Edge وشبكة محلية، مستشعر حقيقي موثق البروتوكول والمعايرة، UGV/AMR حقيقي أو منصة مرجعية ذات واجهة مهمة موثقة، مشغّل ومشرف، Sensor Connect وRobot Connect، وكيل اختبار خارجي، مزود نموذج قابل للاستبدال، حدود سلامة وإيقاف، ثم سيناريو متكامل من القراءة إلى المهمة ثم ACK/Telemetry/Evidence ونتيجة متحقق منها.

## مصفوفة الوضع الراهن

| عنصر القبول | وضع v0.9.3 | الدليل/الحد الحالي | الحالة |
|---|---|---|---|
| Edge computer وشبكة محلية | خادم محلي على Windows/localhost | WSGI وSQLite؛ لا يوجد Edge appliance أو اختبار شبكة مزرعة | جزئي |
| مستشعر حقيقي وبروتوكول ومعايرة موثقان | لا يوجد Driver مادي | REST ingress لقبول تقارير خارجية موسومة `EXTERNAL_REPORTED` ومحاكي مستشعر فقط | غير مكتمل |
| UGV/AMR حقيقي | لا يوجد Driver مادي | سجل مرشحين وعقد Adapter ومحاكي فقط؛ لا يوجد طراز/Firmware/SDK مختبر | غير مكتمل |
| مشغّل بشري | حساب محلي بدور `OPERATOR` | جلسة محلية وصلاحيات خادمية؛ لا توجد هوية موقع/جهاز مستقلة | منفذ محلياً |
| مشرف وصلاحيات منفصلة | حساب محلي بدور `SUPERVISOR` | إنشاء حسابات وإلغاء/إعادة تعيين كلمة مرور وتغيير ذاتي مع إلغاء الجلسات، موافقة المهام، مراجعة Robot Connect ورفع Software Inhibit؛ استعادة رمز الإعداد الأول وCLI diagnostics في v0.9.3 | منفذ محلياً؛ ليس IAM إنتاجياً |
| FarmWeave Core / Mission State / Audit | يعمل في النطاق المحلي المحاكى | مهام وحالات وأحداث وأدلة وتدقيق وSQLite وترقيات | مكتمل للنطاق المحاكى فقط |
| Sensor Connect | واجهة استقبال موجودة | REST/JSON صارم؛ لا يوجد Driver/Calibration لجهاز محدد | جزئي |
| Robot Connect | مرشحو محولات وتكامل وقبول وHeartbeat/Conformance | المحاكي فقط؛ Heartbeat خارجي غير مصادق ولا يثبت وجود جهاز | جزئي |
| Agent Gateway | وكيل REST اختباري | عقد استشاري محدود؛ لا توجد هوية خارجية موثقة أو A2A/MCP إنتاجي | جزئي |
| Model Gateway | Mock وموائمات وProbe | اختبار endpoints؛ inference حقيقي في بيئة المستخدم لم يُثبت باعتماد فعلي | جزئي |
| Safety boundary and stop | Software Dispatch Inhibit وصلاحيات رفعه للمشرف | يمنع الحجوزات الجديدة محلياً؛ لا E-stop مادي ولا Safety PLC | جزئي |
| ACK / telemetry / evidence / verified outcome | دورة غير متزامنة في المحاكي | Events ودليل `SIMULATED`؛ لا Telemetry مادي ولا قياس مستقل | جزئي |
| Authentication / authorization | حسابات محلية وRBAC | PBKDF2، جلسات، CSRF، rate-limit، operator/supervisor؛ لا TLS/MFA/SSO أو هوية جهاز | منفذ محلياً؛ إنتاجياً غير مكتمل |
| Backup / restore | CLI وManifest وSHA-256 وrollback | اختبارات restore/migration على قاعدة مؤقتة؛ لم يُختبر على Edge ميداني | مكتمل في نطاق localhost |
| Field pilot / agronomic validation | لم يبدأ | لا يوجد مستشعر/روبوت/مزرعة/مشرف زراعي موثق للاختبار | غير مكتمل |

## قرار قبول MVP

**NOT ACCEPTED — MVP غير مكتمل.** الحسابات المحلية والأدوار تغطي الفصل البرمجي بين المشغّل والمشرف في نسخة localhost، لكنها لا تحقق هوية جهاز أو اعتماد موقع. الحاجز الحاسم ما زال غياب المستشعر الحقيقي وUGV/AMR الحقيقي واختبار Vertical Slice ميداني من طرف إلى طرف. المحاكاة، سجلات Heartbeat الخارجية، وفحص endpoints لا تعادل تكاملاً ميدانياً.

## حواجز لا يجوز تجاوزها

1. لا Driver قبل تحديد الطراز وFirmware والوثائق الرسمية وحقوق الوصول.
2. لا تحويل `EXTERNAL_REPORTED` إلى `VERIFIED` دون هوية مصدر موثقة ومعايرة واختبارات مستقلة.
3. لا أوامر كتابة/حركة قبل تحديد حدود السرعة والمنطقة وفشل الاتصال والتوقف والمشغل المسؤول ومراجعة سلامة خاصة بالجهاز.
4. Software Dispatch Inhibit ليس E-stop مادياً ولا Safety PLC.
5. حسابات localhost ليست بديلاً عن TLS/MFA/IAM أو machine credentials عند نشر موزع.
6. لا v1.0 قبل اكتمال كل بوابات القبول الإلزامية وتوثيق نتيجة الاختبار الميداني.
