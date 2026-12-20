# نموذج سجل الأدلة والادعاءات — v0.16.1-recovery

## 1. الهدف والحدود

الغرض من سجل الأدلة هو منع الخلط بين:

1. مصدر معلومة أو سجل أصلي.
2. ادعاء منظم مستخلص/مسجل من ذلك المصدر.
3. فحص هوية المصدر ومنشئه وسلامة نسخته.
4. حكم بشري على الادعاء.
5. قرار مؤقت للتعامل مع اختلافين.

السجل طبقة provenance and review workflow. لا يمثل oracle للحقيقة، ولا يثبت بمفرده أن القياس الفيزيائي صحيح.

## 2. الكيانات

### Evidence Source

- `id`, `owner_key`
- `source_type`: OBSERVATION, ASSET_RECORD, MISSION_RECORD, EXECUTION_LOG, AGENT_OUTPUT, NEXUS_OUTPUT, EXTERNAL_DOCUMENT, OPERATOR_NOTE, OTHER
- `evidence_class`: SIMULATED, EXTERNAL_REPORTED, PHYSICAL_REPORTED, USER_PROVIDED, AI_GENERATED, DOCUMENTARY
- `title`, `reference`
- `snapshot_json`: المرجع ولقطة المحتوى التي قدمها المستخدم/النظام عند التسجيل
- `sha256`: بصمة JSON canonical للّقطة
- `review_status`: UNREVIEWED, HUMAN_REVIEWED, REJECTED
- `created_by`, `created_at`, `reviewed_by`, `reviewed_at`, `review_reason`

لا ينفذ النظام جلب URL. ولا يساوي `PHYSICAL_REPORTED` التحقق المستقل: هو label للمنشأ كما سجل، وليس شهادة جهاز أو معايرة.

### Claim

- `id`, `owner_key`
- `subject`, `predicate`
- `value_text`, `value_kind` (NUMBER/TEXT), `value_key`
- `unit`, `context`, `polarity`
- `review_status`: UNREVIEWED, REVIEWED_SUPPORTED, REVIEWED_UNSUPPORTED
- حقول سبب المراجعة وهوية المراجع ووقته
- واحد إلى ثمانية مصادر عبر `claim_sources`

يجب أن تكون كل المصادر المرفقة مملوكة لمساحة العمل نفسها. لا يُقبل ادعاء من دون مصدر مرتبط.

### Claim Conflict

يمثل اختلافاً قابلاً للمقارنة بين ادعاءين لا مجرد اختلاف نصوص في قاعدة البيانات. حالات المعالجة:

- OPEN
- WORKING_A
- WORKING_B
- INCOMPARABLE

اختيار A أو B افتراض عمل مؤقت ولا يغير `review_status` للادعاء.

## 3. قواعد المقارنة

تتم المقارنة فقط عند تطابق:

- `owner_key`
- `subject_key`
- `predicate_key`
- `context_key` الصريح
- `unit_key` بعد إزالة المسافات وتجاهل حالة الأحرف فقط

تختلف القيمة فتنتج `VALUE_DISAGREEMENT`. وإذا اختلفت القطبية بين POSITIVE وNEGATIVE فقد ينتج `POLARITY_DISAGREEMENT`.

تُطبع الأرقام من دون تقريب عشري أو توسعة للأسس الكبيرة: `0.22` و`0.2200` متساويان، بينما لا ينبغي دمج رقمين يختلفان بعد عدد كبير من المنازل. الصفر السالب والصفر العادي يمثلان قيمة واحدة. القيم العددية غير المنتهية في نوع float تُرفض.

لا يوجد تحويل وحدة تلقائي؛ `percent` و`fraction` و`m3/m3` ليست قابلة للمقارنة لمجرد أن القيم قد تكون متقاربة. كما أن ادعاء بلا context يأخذ comparison key منفصلاً ولا ينشئ تعارضاً آلياً مع ادعاءات أخرى.

## 4. سير المراجعة

1. تسجيل مصدر مع type/class وreference أو snapshot.
2. حساب SHA-256 للّقطة المسجلة.
3. إنشاء claim وربطه بمصدر/مصادر ضمن owner واحد.
4. كشف المقارنات المتطابقة سياقياً ووحداتياً وتسجيل الخلافات فقط.
5. مراجعة المصدر: هل جرى فحص هويته/منشئه/سياقه؟ هذا لا يصدق claim تلقائياً.
6. مراجعة الادعاء: هل يسانده المصدر المرفق؟ يجب أن يكون القرار بشرياً ومسبباً.
7. تسوية التعارض: إبقاءه مفتوحاً أو اختيار افتراض عمل مؤقت أو تعليم الادعاءين غير قابلين للمقارنة.

أسباب المراجعة والتسوية تتطلب ثمانية أحرف على الأقل لمنع قرار بلا تفسير. دور المشرف وحده يملك مراجعة/تسوية السجل عند تفعيل المصادقة.

## 5. الأمن وعزل البيانات

- كل select/insert/review مقيد بـowner key.
- يمنع ربط claim بمصدر من owner آخر.
- DEMO لا يستطيع تسجيل فئات PHYSICAL_REPORTED أو EXTERNAL_REPORTED ولا تنفيذ review/disposition.
- بيانات ledger الخاصة بالضيف تُحذف عند تسجيل الخروج، ولا تحذف بيانات مالك آخر.
- كل إضافة/مراجعة/تسوية تولد audit event.
- APIs لا تقدم تنفيذ SQL أو تصفح ملفات أو جلب URL.

## 6. API

| Method | Path | الوظيفة |
|---|---|---|
| GET | `/api/evidence-ledger` | عرض آخر سجلات المصادر والادعاءات والتعارضات لمساحة المستخدم |
| POST | `/api/evidence-ledger/sources` | إنشاء مصدر |
| POST | `/api/evidence-ledger/claims` | إنشاء ادعاء ومقارنته |
| POST | `/api/evidence-ledger/sources/{id}/review` | مراجعة مصدر (SUPERVISOR) |
| POST | `/api/evidence-ledger/claims/{id}/review` | مراجعة ادعاء (SUPERVISOR) |
| POST | `/api/evidence-ledger/conflicts/{id}/disposition` | تسوية اختلاف (SUPERVISOR) |

## 7. قيود الإصدار الحالي

- لا extraction آلي من نص AI.
- لا OCR/PDF ingestion pipeline.
- لا remote URL fetch أو signature verification.
- لا DOI/ORCID/vendor identity verification.
- لا calibration authority ولا device certificate verification.
- لا unit conversion.
- لا semantic/vector search.
- الواجهة تعرض أحدث 200 مصدر/ادعاء/تعارض في كل قائمة؛ لا توجد pagination بعد.
- بصمة SHA-256 تخص snapshot الذي خزنه النظام؛ إذا تغير المصدر الخارجي ولم يتم تسجيل نسخة جديدة فلن يعرف النظام ذلك.

## 8. التطوير المستقبلي

- Source adapters من observations/mission events/device telemetry مع source identity موثق.
- Hash للملفات الثنائية الأصلية مع metadata canonical ووقت الالتقاط وsignature عند توافرها.
- تقييم جودة المصدر بحسب chain-of-custody، معايرة sensor، manufacturer identity، clock quality، location provenance.
- pagination وretention/archival policies.
- evidence bundles لنتائج المهمات وربط كل claim بـexact event and device IDs.
- إبقاء المراجعة البشرية منفصلة عن درجات model confidence؛ الثقة الاحتمالية ليست إثباتاً.
