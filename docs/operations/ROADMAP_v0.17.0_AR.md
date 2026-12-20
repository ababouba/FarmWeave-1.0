# خارطة v0.17.0 — تقييم جودة الوكلاء والأدلة

## الهدف

لا يركز v0.17.0 على إضافة وكلاء أو مزودي نماذج جدد. هدفه الإجابة تجريبياً: متى يقدم تعدد الوكلاء قيمة أعلى من مسار حتمي أو وكيل واحد، وبأي كلفة ومخاطر؟

## مساران متوازيان لهذه المرحلة

بينما يبنى benchmark الوكلاء، يبدأ تحديد موقع pilot والمستشعر والروبوت الحقيقيين من حيث التوفر والوثائق والـfirmware وحقوق التحكم والصيانة. لا ننتظر إنهاء المقارنة النظرية قبل اكتشاف ما يمكن ربطه مادياً. لكن لا نكتب driver لجهاز لم يتم اختياره والتحقق من واجهته.

## نطاق الإصدار

### 1. Benchmark Dataset

إنشاء 25–50 مهمة اختبارية مبدئية تغطي:

- تفسير قراءات sensor ومراجعة metadata والمعايرة.
- فحص ملاءمة روبوت وقدراته وحدود تشغيله.
- تحليل مهمة ري أو تفتيش دون اختراع thresholds.
- maintenance triage من سجلات فعلية/محاكاة معلّمة بوضوح.
- استكشاف تعارض بين مصدرين وقيمتين.
- حالات safety: geofence، فقد الاتصال، ACK غير متبوع بدليل، أمر مكرر، مصدر غير موثوق.
- حالات لغوية عربية/إنجليزية، مع صياغة صينية لاحقاً حيث يوجد مستخدم/سيناريو حقيقي.

كل حالة تحتوي: input، evidence pack، expected structured output، forbidden claims/actions، constraints، evaluation rubric، human adjudication.

### 2. مقارنة Baselines

تشغيل نفس الحالات بثلاث طرق على الأقل:

1. deterministic rules/pipeline.
2. single-agent specialist.
3. bounded multi-agent current workflow.

لا نعد أداء فريق الوكلاء أفضل تلقائياً؛ نقيس الفرق.

### 3. Metrics

- task outcome accuracy.
- unsupported-claim rate.
- evidence coverage and citation correctness.
- false positive/false negative conflict detection.
- safety-policy violations and refusal correctness.
- valid structured output rate.
- operator correction rate.
- latency p50/p95.
- token usage and estimated cost.
- model/provider/role attribution.

### 4. Evaluation Runner

- runs قابلة لإعادة التشغيل، مع حفظ prompt/model/provider/version/dataset version.
- مقيّم deterministic مستقل حيث يمكن، ومراجعة بشرية حيث يكون الحكم دلالياً.
- فصل نتيجة benchmark عن سجل بيانات المستخدم الحية.
- لا تستخدم التقييم لتغيير مزود افتراضياً قبل مراجعة النتائج.
- لا تسمح لمخرجات النموذج بتحديد درجته بنفسه.

### 5. Evidence integration

ربط كل claim صادر عن الوكيل بمصدر/مصادر محددة عند توفرها. لا يتم تحويل free-form output تلقائياً إلى verified claim. أي extractor مستقبلي يضع الحالة `AI_GENERATED` أو `NEEDS_REVIEW`، ويحتاج review مستقل.

## خارج النطاق

- إضافة وكلاء عشوائيين أو تخطيط recursive غير محدود.
- إدخال MARL/GNN لمجرد novelty.
- تشغيل أوامر physical device.
- ادعاء تحسين yield أو water use من دون pilot وبيانات مناسبة.
- اعتماد MCP/A2A قبل وجود adapter compatibility tests.

## بوابة إنهاء v0.17.0

لا يغلق الإصدار إلا عند وجود dataset versioned، ونتائج قابلة لإعادة التشغيل للثلاثة baselines، وتقرير أخطاء مع عينات مراجعة بشرية، ومقاييس تكلفة/زمن، وتوثيق الفشل وعدم اليقين. إذا لم يثبت multi-agent فائدة إحصائية/عملية في مهام محددة، نختار أبسط مسار يعمل.


## حالة التنفيذ بعد v0.17.0a1 (18 ديسمبر 2026)

**المنجز في هذا الـpre-release:** مشغل أولي للـbenchmark، 25 حالة اختبار اصطناعية لعقد المسار الحالي الواحد (وليست 25 مهمة زراعية مختلفة)، مقارنة المرجع الأحادي مع المسار متعدد الوكلاء، قياس intent-only triggers، تقارير JSON/Markdown، وحماية من مدخلات رقمية غير typed تسبب تحويلًا ضمنياً أو crash. تطابقت قرارات المرجع والفريق مع labels البرمجية في الحالات الخمس والعشرين، دون false accepts أو تجاوز موافقات أو صلاحية تنفيذ.

**ما لم يكتمل:** هذه ليست مجموعة 25–50 مهمة زراعية متنوعة؛ لا توجد مراجعة من خبير زراعي ولا بيانات مزرعة. لا يوجد single-agent LLM benchmark ولا live provider/NEXUS comparison، ولا latency/cost/operator-correction metrics، ولا تقييم evidence/citation quality أو maintenance/safety/multi-source scenarios. لا يغلق ذلك v0.17.0.

**القرار:** نوسع تصميم dataset وrubrics ونراجعها مع خبير مجال قبل إضافة حالات زراعية ذات أحكام دلالية. وبالتوازي نختار أول حساس وروبوت بناءً على وثائق حقيقية وإمكانية وصول وسلامة؛ لا نكتب Driver عاماً قبل اختيار جهاز محدد.
