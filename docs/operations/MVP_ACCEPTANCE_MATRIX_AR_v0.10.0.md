# مصفوفة قبول FarmWeave v0.10.0

**الإصدار:** 0.10.0  
**قاعدة البيانات:** SQLite schema v11  
**النطاق المختبر:** Local multi-agent DAG + simulated inspection فقط  
**قرار MVP المادي:** **NOT ACCEPTED**

## أ. قبول Multi-Agent المحلي

| البوابة | الحالة | دليل القبول / الحد |
|---|---|---|
| عقد AgentAdapter موحد | PASS | `AgentContext`, `AgentTaskSpec`, `AgentStepResult` وعقد الوكيل |
| Registry صريح | PASS | الكود فقط يضيف الوكلاء؛ المرشحون الخارجيون لا يحملون ككود |
| Dependency DAG | PASS | 9 خطوات، واعتماديات صريحة |
| تشغيل مستقل بالتوازي | PASS | اختبار حاجز يثبت التزامن بين أول ثلاثة متخصصين |
| سجل تشغيل وخطوات وأحداث | PASS | SQLite v11 + API قراءة تفصيلية |
| فشل متخصص مطلوب | PASS | `DEGRADED_BLOCKED` ولا ينشأ مقترح |
| فرض حدود السلطة مركزياً | PASS | `ADVISORY_ONLY`, `execution_enabled=false` |
| مقترح مع موافقة بشرية | PASS | المهمة الناتجة تبقى `WAITING_APPROVAL` |
| idempotency حسب Observation | PASS | لا يبدأ تشغيل ثانٍ للملاحظة نفسها |
| استرداد بعد restart | PASS جزئي | يوسم `RUNNING` كـ`INTERRUPTED` ولا يعيد الطلب تلقائياً |
| مراجعا نموذج اختياريان | PASS في اختبارات Fake Gateway | لا يوجد في هذا التحقق استدعاء حي لمزوّد فعلي |
| توازي مراجعي النموذج وعزل السياق | PASS | حاجز اختبار يثبت التزامن، ولا يرى أي مراجع مخرجات المراجع الآخر |
| فشل مراجع نموذج اختياري | PASS | يسجل `DEGRADED` وتحذيراً، ولا يمنح سلطة ولا يمنع وحده المقترح الحتمي |
| تجميع نتائج مراجعي النموذج | PASS | Policy Gate يجمع uncertainties/issues وحالة المراجعين؛ النتائج استشارية فقط |
| Provider connectivity/model quality | NOT VERIFIED | لم يتم إثبات اتصال OpenAI أو Ollama فعلي ولا جودة تشخيص زراعي |
| استقلال مزودي/نماذج المراجعة | NOT BUILT | المراجعان يستخدمان Model Gateway المضبوط نفسه؛ اختلاف الأدوار لا يعني استقلالاً معرفياً |
| Tool broker وpermission enforcement للأدوات | NOT BUILT | لا توجد أدوات تنفيذ عامة للوكلاء |
| Durable resume/replay/attempt lineage | NOT BUILT | لا توجد إعادة استئناف أو إعادة محاولة صريحة |
| Dynamic planning/replanning | NOT BUILT | DAG ثابت في هذا الإصدار |
| Agent memory/blackboard versioning | NOT BUILT | المخرجات السابقة داخل سياق التشغيل فقط؛ تحفظ الخطوات في سجل التشغيل |
| A2A/MCP wire interoperability | NOT BUILT | لا يوجد remote task execution compliant |

## ب. قبول التكامل الميداني

| المجال | الحالة | سبب عدم القبول |
|---|---|---|
| حساس حقيقي | NOT ACCEPTED | لا يوجد Driver مادي محدد ومختبر |
| UGV/AMR حقيقي | NOT ACCEPTED | لا يوجد Driver مادي/واجهة مهمة/اختبار قبول لطراز معلوم |
| UAV/Drone | NOT ACCEPTED | لا يوجد Adapter ميداني ولا تحقق إطار/ملاحة/سلامة |
| جرارات ومعدات | NOT ACCEPTED | لا توجد واجهات/صلاحيات تحكم/حماية مثبتة |
| هوية جهاز مشفرة | NOT ACCEPTED | تقارير ingress الحالية لا تثبت هوية الجهاز تشفيرياً |
| Physical E-stop / Safety PLC | NOT ACCEPTED | لا يوجد تكامل مادي معتمد |
| HIL / Field pilot | NOT ACCEPTED | لا يوجد اختبار على جهاز وبيئة فعلية |
| إثبات نتيجة زراعية | NOT ACCEPTED | لا يوجد تحقق agronomic ضد مرجع أو تجربة ميدانية |

## ج. شروط التقدم التالية

1. اختيار جهاز استشعار حقيقي واحد وتثبيت الهوية والطراز وFirmware والوثائق الرسمية وطريقة الاتصال.
2. اختيار UGV/AMR واحد مع SDK/task API الرسمي ونمط command/ack/event، وتحديد حدود القراءة/الكتابة.
3. بناء adapter اختبار مستقل لكل جهاز واجتياز conformance وfault tests.
4. إضافة Agent task profile للمهمة الزراعية الفعلية بعد أن يثبت معنى البيانات الزراعية ومعايرتها، لا بناءً على threshold تجريبي وحده.
5. إضافة tool broker محدود فقط عند وجود احتياج مبرر، مع موافقة وإيقاف محلي ومفاتيح idempotency وسجل تدقيق.
6. إثبات end-to-end HIL/field pilot قبل أي إعلان قبول مادي.

## الحكم

نجح أساس تنسيق عدة متخصصين داخل التطبيق، لكنه ليس منصة وكلاء عامة ذاتية، ولا نظاماً زراعياً ميدانياً مثبتاً. يجب الحفاظ على هذا الحد في التسويق والتوثيق وقرارات البناء.
