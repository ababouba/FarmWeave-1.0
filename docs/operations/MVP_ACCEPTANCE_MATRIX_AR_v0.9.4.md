# مصفوفة قبول MVP — FarmWeave v0.9.4

## المعيار المرجعي

تعتمد هذه المصفوفة على `docs/architecture/MASTER_BLUEPRINT_v3.0_AR.md`، القسم 19 «أول إثبات عملي — Vertical Slice». المطلوب Edge وشبكة محلية، مستشعر حقيقي ببروتوكول ومعايرة موثقين، روبوت UGV/AMR حقيقي أو منصة مرجعية بواجهة مهمة موثقة، مشغّل ومشرف، Sensor/Robot Connect، وكيل اختبار خارجي، مزود نموذج، حدود سلامة وإيقاف، ثم نتيجة ميدانية قابلة للتحقق المستقل.

## الحالة في v0.9.4

| عنصر القبول | التنفيذ الحالي | الدليل والحدود | الحالة |
|---|---|---|---|
| Browser / Core / API / DB | تطبيق محلي متكامل للمسار المحاكى | 176 Python و45 JS + تشغيل مستقل | مكتمل محلياً فقط |
| دخول دون حساب للتجربة | جلسة `DEMO` مؤقتة من زر أعلى نموذج الإعداد | لا ينشئ حساباً؛ دورة محاكاة كاملة عبر HTTP | مكتمل للتقييم المحلي فقط |
| مشغّل ومشرف | `OPERATOR` و`SUPERVISOR` وصلاحيات خادمية | RBAC وCSRF والجلسات وإدارة الحسابات | مكتمل محلياً؛ IAM إنتاجي غير مكتمل |
| مستشعر حقيقي / Driver / معايرة | غير موجود | محاكي + REST ingress خارجي مصنف `EXTERNAL_REPORTED`؛ وضع الضيف يمنع external ingress | غير مكتمل |
| UGV/AMR حقيقي وواجهته | غير موجود | سجل مرشحين وعقد Adapter ومحاكي فقط | غير مكتمل |
| Sensor Connect | REST/JSON موحد وجزء من التحقق | لا Driver محدد أو calibration evidence | جزئي |
| Robot Connect | Candidate Registry وHeartbeat وConformance | التقارير الخارجية غير مصادقة ولا تثبت جهازاً فعلياً | جزئي |
| Agent Gateway | وكيل داخلي + عميل REST استشاري خارجي | وضع الضيف يمنع النداءات الخارجية؛ لا A2A/MCP إنتاجي | جزئي |
| Model Gateway | Mock + موائمات OpenAI-compatible/Ollama + probes | لم يثبت live inference على اعتماد مستخدم حقيقي في اختبار هذا الإصدار | جزئي |
| Mission lifecycle | Observation → Proposal → Approval → Dispatch → Events → Evidence | اكتمال الدورة محاكاة فقط، واختبار عملية HTTP مستقل | مكتمل للمحاكاة فقط |
| Software safety boundary | Dispatch Inhibit دائم في SQLite | يمنع حجوزات جديدة؛ ليس E-stop ولا يوقف روبوتاً متحركاً | جزئي |
| Device / bridge identity | غير منفذ | لا certificates أو M2M authentication | غير مكتمل |
| Edge/network resilience | localhost single-process | لا Edge target ولا شبكة مزرعة اختُبرت | غير مكتمل |
| Field pilot / verified agronomic result | لم يبدأ | لا أجهزة أو موقع أو نتائج مستقلة | غير مكتمل |

## ما يعنيه وضع الضيف

وضع `DEMO` ليس حساباً مجهولاً إنتاجياً. هو جلسة مؤقتة في ذاكرة الخادم، تتيح اختبار المحاكي المدمج. يمكن للضيف إنشاء قراءات ومقترحات ومهمات محاكاة واعتمادها وإرسالها إلى المحاكي، لكنه لا يستطيع إدخال Heartbeat أو Sensor observation خارجي، أو تعديل أدلة قبول تكامل مادي، أو استدعاء وكيـل/نموذج بعيد، أو إدارة الحسابات، أو رفع Software Dispatch Inhibit. تبقى سجلات SQLite بعد الخروج. تم فرض الحدود في Backend.

## قرار القبول

**LOCAL SIMULATOR EVALUATION: ACCEPTED.**

**PHYSICAL MVP: NOT ACCEPTED.** يظل غياب مستشعر فعلي وUGV/AMR فعلي واختبار السلامة/الإيقاف والـVertical Slice الميداني فجوة مانعة. التقدير الهندسي الموزون **53.62%** فقط؛ لا انتقال إلى 1.0 قبل إغلاق كل بوابات القبول الميداني.
