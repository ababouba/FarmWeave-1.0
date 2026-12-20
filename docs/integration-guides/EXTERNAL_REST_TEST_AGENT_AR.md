# اختبار وكيل REST خارجي — FarmWeave 0.9.1

## ما الذي نختبره؟

يتيح هذا المسار إجراء تبادل REST حقيقي مع وكيل اختبار خارجي مُعدّ على الخادم. الوكيل يستقبل قراءة محاكاة محددة، ثم يعيد توصية مقيدة إلى أحد الشكلين `NO_ACTION` أو `PROPOSE_INSPECTION` مع المهارة `inspect_zone` فقط.

الرد **استشاري فقط**. لا ينشئ FarmWeave مهمة، ولا يغيّر حالة المهمة، ولا يمنح الوكيل ثقة أو اتصالاً دائماً، ولا يسمح له بالموافقة أو إرسال أوامر للأجهزة.

## تجربة محلية باستخدام الوكيل التجريبي المرفق

1. شغّل `start_test_agent_windows.bat` في نافذة منفصلة. سيستمع الوكيل التجريبي على `127.0.0.1:8787` فقط.
2. أنشئ ملف `.env` في جذر FarmWeave من نسخة `.env.example`، وأضف:

```dotenv
FARMW_TEST_AGENT_URL=http://127.0.0.1:8787
FARMW_TEST_AGENT_TIMEOUT_SECONDS=8
```

3. شغّل `start_windows_with_test_agent.bat` أو شغّل FarmWeave بعد ضبط المتغيرات في بيئة العملية.
4. في **Agent Gateway** سجّل مرشحاً بالاسم الدقيق `FarmWeave Demo REST Agent`، النقل `REST_ADAPTER`، والصلاحيات `read:observations` و`propose:missions`.
5. أنشئ قراءة مستشعر محاكاة من Observations. سيظهر زر **Test REST agent** على بطاقة المرشح.
6. اضغط الزر. يعرض FarmWeave القرار والسبب، ويحفظ الحدث في Audit Trail.

الوكيل التجريبي يستخدم عتبة توضيحية فقط لإظهار مسار العقد؛ ليست نصيحة زراعية ولا نقطة ضبط للري.

## عقد الاستجابة

مرجع العقد: `contracts/external-agent-proposal.schema.json`.

الحقول المطلوبة حصراً: `agent_id`, `version`, `decision`, `reason`, `requested_skill`, `confidence`. أي حقل إضافي ــ خصوصاً `command` أو بيانات حركة ــ يؤدي إلى رفض الرد. يجب أن يطابق `agent_id` اسم المرشح المسجل. الاستجابة لا تُعامل كهوية موثقة؛ هي تطابق تسمية متوقعة فقط.

## تهيئة وكيل بعيد

- استخدم HTTPS فقط للمضيف البعيد.
- أضف اسم المضيف الصريح إلى `FARMW_AGENT_ALLOWED_HOSTS`.
- اضبط `FARMW_TEST_AGENT_TOKEN` على الخادم؛ يتطلب الاتصال البعيد رمز Bearer.
- لا تضع endpoint أو token في طلب المتصفح أو سجل المرشح.
- لا يتبع العميل HTTP redirects، ويحدد مهلة وحجم الاستجابة.
- لا يُسمح بنقل غير مشفر إلا لخدمة loopback محلية.

## ما لا يمثله هذا التكامل

هذا REST test adapter أولي، وليس A2A أو MCP implementation، ولا يوفّر هوية تشفيرية أو OAuth أو إدارة مفاتيح دورية أو تقييم ثقة إنتاجياً. المرشح يبقى `UNVERIFIED` و`connected=false` و`execution_enabled=false` حتى بعد نجاح الاختبار. لا يُعتبر بديلاً عن اختبار وكيل حقيقي تحت متطلبات النشر والأمن.
