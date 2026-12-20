# دليل بوابة مزودي النماذج المتعددة — FarmWeave v0.13.0 (الخط الأساسي التاريخي)

## 1. ما الذي تغير؟

كان FarmWeave حتى v0.12.0 يقرأ مزود نموذج واحداً من متغير بيئة عام. في v0.13.0 أضيفت بوابة متعددة المزودين مع أربعة مسارات استخدام مستقلة ومحفوظة في SQLite:

| المسار | الاستخدام | متى يُستدعى؟ |
|---|---|---|
| `default` | تلخيص الملاحظات والاستشارات العامة | خدمات الملخص والاستشارة |
| `chat` | محادثات Agent Studio | عند إرسال رسالة إلى وكيل المحادثة |
| `agents` | مراجعو النماذج في Multi-Agent | للمحلل الميداني ومتحدي السلامة الاختياريين |
| `transcription` | تفريغ الصوت على الخادم | بعد طلب التفريغ صراحةً |

اختيار مسار `agents` لا يُفعّل مراجعي النماذج وحده؛ يجب تفعيل `FARMW_AGENT_LLM_ENABLED=1` وإعادة تشغيل الخادم. ويستخدم المراجعان المسار/النموذج نفسه حالياً، لذلك لا نصفهما بأنهما إجماع بين مزودين مستقلين.

## 2. كتالوج المزودين

يحتوي الإصدار على 22 مدخلاً:

1. FarmWeave Deterministic Mock — يعمل دون اتصال أو مفتاح، وليس نموذجاً توليدياً.
2. OpenAI — موائم Responses API أصلي افتراضياً، مع Chat Completions كخيار توافق.
3. Anthropic Claude — موائم Messages API أصلي.
4. Google Gemini — موائم GenerateContent أصلي.
5. DeepSeek — OpenAI-compatible.
6. Alibaba Cloud Qwen / Model Studio — Chat Completions افتراضياً، وResponses-compatible اختيارياً.
7. Groq — Chat Completions افتراضياً، وResponses API اختيارياً (Beta).
8. OpenRouter — OpenAI-compatible.
9. Mistral — OpenAI-compatible.
10. Together AI — OpenAI-compatible.
11. Fireworks AI — OpenAI-compatible.
12. Cerebras — OpenAI-compatible.
13. xAI — OpenAI-compatible.
14. SambaNova — OpenAI-compatible.
15. NVIDIA NIM — OpenAI-compatible.
16. Perplexity — OpenAI-compatible.
17. Novita AI — OpenAI-compatible.
18. DeepInfra — OpenAI-compatible.
19. Hugging Face Inference Providers — OpenAI-compatible chat router.
20. Nebius AI Studio — OpenAI-compatible.
21. Custom OpenAI-compatible — endpoint مخصص يضبطه مشرف الخادم.
22. Ollama — موائم محلي أصلي.

**عدد الموائمات ليس وعداً بأن كل خاصية متاحة لدى كل حساب أو نموذج.** قد تختلف رؤية الصور، والتفريغ الصوتي، وJSON mode، وقائمة النماذج، وحدود السياق حسب المزود والمنطقة والنموذج وخطة الحساب.

لم تُضف في هذا الإصدار موائمات أصلية لـ Azure OpenAI أو AWS Bedrock أو Google Vertex AI أو Cohere Native API؛ فهذه تتطلب آليات مصادقة أو عقود طلب/استجابة مختلفة. لا يُعدّ خيار Custom بديلاً عاماً لها إلا إذا قدم الخادم واجهة OpenAI-compatible متوافقة فعلاً.

## 3. إعداد المفاتيح في v0.13.0 (تاريخي)

في v0.13.0 لم تكن هناك واجهة لإدخال المفاتيح؛ كانت بيانات الاعتماد تأتي من `.env` على الخادم فقط. هذا القيد أُزيل في v0.13.1، وأُصلحت إرشادات الواجهة وصلاحيات العرض في v0.13.2. لا تستخدم التعليمات التالية بوصفها المسار الحالي إلا عند تشغيل v0.13.0 دون تحديث.

لإعداد الإصدار التاريخي، أوقف FarmWeave، انسخ `.env.example` إلى `.env` عند عدم وجود الملف، أضف المفتاح ومعرّف النموذج، ثم أعد تشغيل الخادم. مثال OpenAI:

```dotenv
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=ضع_المفتاح_على_الخادم
OPENAI_MODEL=معرف_نموذج_متاح_لحسابك
OPENAI_API_MODE=responses
OPENAI_TRANSCRIPTION_MODEL=whisper-1
```

لا تضع المفاتيح في ملفات الواجهة أو المستودع أو المحادثات. راجع دليل v0.13.1 للإدخال من الواجهة والخزنة المشفرة.

## 4. اختيار المسارات من الواجهة

بعد إعادة تشغيل الخادم:

1. سجل الدخول بحساب Supervisor.
2. افتح **Model Gateway**.
3. في بطاقة المزود راجع حالة وجود المفتاح. وجود المفتاح لا يعني أن الاتصال نجح.
4. اضغط **Discover models** لجلب قائمة النماذج من واجهة البيانات الوصفية للمزود. يمكن أن لا يدعم بعض المزودين هذا المسار أو يقيّدوه؛ عندها أدخل Model ID يدوياً.
5. اختر لكل مسار Provider وModel ID واضغط Save route.
6. كرر ذلك للمسارات `default`, `chat`, `agents`, `transcription` حسب حاجتك.

المسارات مستقلة؛ يمكن مثلاً استخدام Gemini للمحادثة وClaude للمراجعة وGroq للتفريغ، بشرط ضبط المفاتيح والمعرفات والقدرات المطلوبة.

## 5. الاختبار: الوصول مقابل الاستدلال

هناك اختباران مختلفان:

### Test API access

- يستدعي نقطة metadata مثل `/models`، أو `/v1/models` في Claude، أو `/models` في Gemini، أو `/api/tags` في Ollama.
- لا يرسل prompt ولا بيانات مزرعة.
- نجاحه يثبت إمكانية الوصول إلى metadata فقط، ولا يثبت أن توليد النموذج أو الصور أو الصوت يعمل.

### Test model inference

- يرسل prompt اصطناعياً قصيراً ثابتاً إلى النموذج المحدد.
- لا يرسل قراءات حساسات أو صوراً أو مهام أو بيانات مستخدم.
- يختبر أن النموذج المحدد أعاد استجابة فعلية.
- **قد يترتب عليه احتساب مالي**؛ لذلك يظهر تحذير في الواجهة ويسجل الاستدعاء في سجل الاستخدام.

## 6. القدرات حسب البروتوكول

| الفئة | النص | صور | تفريغ صوتي | ملاحظة |
|---|---|---|---|---|
| OpenAI Responses | نعم | إذا كان النموذج يدعم الرؤية | عبر endpoint المتوافق للتفريغ | الوضع الافتراضي لـOpenAI |
| Qwen Responses-compatible | نعم | حسب النموذج | غير مدعوم عبر هذا الموائم | اختياري؛ Chat Completions هو الافتراضي |
| Groq Responses | نعم | حسب النموذج | endpoint منفصل مهيأ | اختياري وBeta؛ Chat Completions هو الافتراضي |
| Claude Messages | نعم | عبر image blocks ونموذج رؤية | غير متاح عبر هذا الموائم | موائم أصلي |
| Gemini GenerateContent | نعم | حسب النموذج | إدخال صوتي/تفريغ بصيغة مطالبة حسب النموذج | موائم أصلي |
| OpenAI-compatible providers | نعم إذا وافق endpoint | حسب النموذج والمزود | لبعض المزودين فقط | لا تفترض دعم جميع الخصائص |
| Ollama | نعم | حسب النموذج المحلي | لا عبر موائم هذا الإصدار | محلي |
| Mock | ردود حتمية محدودة | لا يحلل البكسلات | لا | لا يستخدم شبكة أو رصيد API |

المزودون ذوو مسار تفريغ خادم مهيأ في هذا الإصدار: OpenAI وGroq وGemini وHugging Face. يجب التحقق من النموذج المحدد وصيغة الصوت المدعومة لدى المزود.

## 7. الاستخدام والتكلفة

تسجل `model_gateway_calls`:

- المسار والعملية والمزود ومعرف النموذج.
- حالة النجاح أو الفشل ورمز الخطأ الآمن.
- الرموز الداخلة والخارجة والإجمالية إذا أعادها المزود.
- زمن الاستجابة ومعرّف الطلب إن توفر.
- التكلفة فقط عندما يعيد upstream حقلاً قابلاً للاستخدام.

`NULL` أو غياب التكلفة لا يعني أن الطلب مجاني؛ معناه أن هذه الطبقة لم تحصل على قيمة موثوقة. لوحة حساب المزود هي المرجع النهائي للفوترة.

## 8. الحدود الحالية

- لا يوجد failover عام تلقائي بين المزودين. لا يعاد إرسال مطالبة مدفوعة تلقائياً إلى مزود آخر عند الفشل.
- لا يوجد streaming token-by-token في واجهة المحادثة بعد.
- لا يوجد تجاوز تلقائي لاختيار النموذج بناءً على الجودة أو التكلفة أو زمن الاستجابة.
- لا يوجد provider override مستقل لكل وكيل متخصص؛ مراجعو النماذج يستخدمون مسار `agents` المشترك.
- لا يوجد مخزن أسرار مشفر داخل التطبيق؛ تبقى المفاتيح في `.env` على الخادم.
- لا يوجد تحقق حي من مفاتيح صاحب المشروع في هذه الحزمة؛ يجب إجراء الاختبار من بيئته بعد إدخال بيانات حسابه.
- مخرجات النماذج استشارية؛ لا تملك اعتماد المهمات أو كتابة قاعدة البيانات أو إرسال أوامر أجهزة.

## 9. مراجع البروتوكولات الرسمية

تم اختيار شكل الطلبات والمسارات من وثائق المزودين الرسمية، لا من أسماء النماذج وحدها. راجع الوثائق عند تغيير النموذج أو المنطقة لأن العقود والقدرات قد تتغير:

- OpenAI Responses API: https://platform.openai.com/docs/api-reference/responses
- Anthropic Messages API: https://docs.anthropic.com/en/api/messages
- Gemini GenerateContent: https://ai.google.dev/api/generate-content
- DeepSeek API: https://api-docs.deepseek.com/
- Alibaba Model Studio OpenAI compatibility: https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope
- Alibaba Model Studio Responses API compatibility: https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope
- Groq Chat Completions API: https://console.groq.com/docs/api-reference#chat-create
- Groq Responses API (Beta): https://console.groq.com/docs/api-reference#responses-create
- OpenRouter API: https://openrouter.ai/docs/api-reference/overview
- Mistral API: https://docs.mistral.ai/api/
- Hugging Face Inference Providers: https://huggingface.co/docs/inference-providers/tasks/chat-completion
- DeepInfra OpenAI-compatible API: https://deepinfra.com/docs/openai_api

هذه القائمة مراجع لواجهات البروتوكول، وليست ضماناً لتوافر نموذج أو قدرة بعينها في حسابك.

## 10. الترحيل

يرتفع مخطط SQLite من v12 إلى v13 عبر إنشاء:

- `model_gateway_routes`: اختيار Provider/Model لكل مسار.
- `model_gateway_calls`: سجل الاستدعاءات والاستخدام.

لا تخزن هذه الجداول مفاتيح API أو نصوص المحادثات أو الصور. خذ نسخة احتياطية من `data/farmweave.sqlite3` قبل الترقية.
