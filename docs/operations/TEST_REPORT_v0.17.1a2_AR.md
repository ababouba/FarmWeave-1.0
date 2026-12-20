# تقرير الاختبار — FarmWeave v0.17.1a2

**التاريخ:** 18 ديسمبر 2026  
**الأساس:** v0.17.1a1  
**موضوع الإصلاح:** خطأ 404 في اكتشاف نماذج OpenRouter بسبب استخدام عنوان endpoint كاملاً بدلاً من API base URL.

## الإصلاح

أصبحت عناوين OpenRouter التالية تُعاد إلى جذر API عند الحفظ والقراءة والاكتشاف:

- `https://openrouter.ai/api/v1/chat/completions` → `https://openrouter.ai/api/v1`
- `https://openrouter.ai/api/v1/responses` → `https://openrouter.ai/api/v1`
- `https://openrouter.ai/api/v1/models` → `https://openrouter.ai/api/v1`

ثم يستخدم الاكتشاف المسار الصحيح `GET https://openrouter.ai/api/v1/models`. كما تظهر تعليمات صريحة في الواجهة باللغات الإنجليزية والصينية المبسطة والعربية.

## نتائج التحقق

| الاختبار | النتيجة |
|---|---:|
| Python unittest | **345/345 PASS** |
| Frontend smoke tests | **76/76 PASS** |
| OpenRouter normalization from vault | PASS |
| Existing vault endpoint override repair | PASS |
| Discovery URL exact path | PASS |
| Provider catalogue remains 22 entries | PASS |

تم تشغيل Python عبر `python -m unittest discover -s tests -p 'test_*.py'` في دفعة واحدة، وبلغ الزمن قرابة 28 ثانية.

## حدود الاختبار

- لم يُستخدم مفتاح API حي ولم تُرسل مطالبة إلى OpenRouter.
- هذا الإصلاح يغلق خطأ بناء المسار الذي ظهر في الصورة؛ ولا يثبت صلاحية المفتاح أو إتاحة النموذج لحساب المستخدم.
- لا يغير أي مزود آخر أو بروتوكول آخر.


## الفرق بين اختبار الوصول واختبار الاستدلال

- زر **اختبار وصول API** يفحص مسار metadata الخاص بالمزود (في OpenRouter يرسل `GET /api/v1/models`) ويثبت أن المفتاح/المسار قادران على الوصول إلى كتالوج المزود. لا يرسل مطالبة إلى النموذج ولا يثبت أن التوليد يعمل.
- زر **اختبار استدلال النموذج** يرسل مطالبة اصطناعية قصيرة إلى النموذج المحدد. هذا اختبار توليد فعلي وقد يُحتسب من مزود API.

لذلك بعد نجاح اكتشاف النماذج، اختبر الاستدلال بمطالبة اصطناعية واحدة قبل تحويل الاستخدام الفعلي من `mock` إلى النموذج الحي.
