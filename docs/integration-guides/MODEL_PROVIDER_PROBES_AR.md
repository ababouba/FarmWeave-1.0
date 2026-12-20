# اختبار اتصال مزود النموذج — FarmWeave 0.9.1

تتيح صفحة **Model Gateway** زر **Test provider connection** لإجراء فحص محدود للمزود النشط.

| المزوّد | طلب الفحص | ما الذي يتحقق منه؟ |
|---|---|---|
| Mock | لا يوجد اتصال شبكي | أن الموائم المحلي الحتمي جاهز |
| OpenAI-compatible | `GET /models` مع Bearer token من الخادم | الوصول إلى الواجهة وظهور معرف النموذج المحدد إن أعادت الواجهة قائمة النماذج |
| Ollama | `GET /api/tags` | الوصول إلى الخدمة المحلية ووجود وسم النموذج المحدد |

لا يرسل الفحص مطالبة، ولا ملاحظة مستشعر، ولا بيانات مهمة. لا يُرسل مفتاح API إلى المتصفح أو سجل التدقيق. يُسجل سجل التدقيق اسم المزود والحالة فقط.

## التهيئة

يقرأ FarmWeave ملف `.env` في جذر المشروع عند بدء العملية، دون استبدال متغيرات البيئة المحددة مسبقاً على مستوى النظام.

مثال OpenAI-compatible:

```dotenv
FARMW_MODEL_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your-server-side-key
OPENAI_MODEL=gpt-4.1-mini
FARMW_MODEL_TIMEOUT_SECONDS=12
```

مثال Ollama:

```dotenv
FARMW_MODEL_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2
FARMW_MODEL_TIMEOUT_SECONDS=12
```

أعد تشغيل FarmWeave بعد تعديل `.env`. لا ترفع هذا الملف إلى Git أو تشاركه. يرفض الفحص عناوين HTTP البعيدة، عناوين URL المضمنة فيها بيانات اعتماد، واستجابات Redirect. يسمح HTTP لخدمات loopback المحلية فقط.

## تفسير النتائج

- `READY`: موائم Mock المحلي جاهز.
- `REACHABLE`: المزود قابل للوصول والنموذج ظاهر.
- `MODEL_NOT_LISTED` أو `MODEL_NOT_INSTALLED`: الخدمة قابلة للوصول لكن النموذج غير ظاهر في قائمة النماذج.
- `NOT_CONFIGURED`: إعداد أساسي مفقود، مثل مفتاح API.
- `UNAVAILABLE`: فشل الاتصال أو تحقق URL.

ظهور المزود في قائمة النماذج لا يثبت جودة المخرجات أو صلاحية الاستخدام الزراعي. بعد نجاح الفحص يمكن اختبار **Generate advisory summary** على قراءة محددة. تظل النتيجة استشارية وغير مخولة بتغيير المهمة أو التحكم بجهاز.
