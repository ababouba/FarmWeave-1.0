# تقرير التحقق — FarmWeave v0.13.3

## التحقق الوظيفي

| الفحص | النتيجة |
|---|---:|
| Python unit/integration tests | 285 PASS |
| Python subtests | 80 PASS |
| JavaScript frontend tests | 68 PASS |
| Python compileall | PASS |
| First Supervisor HTTP end-to-end | PASS |
| Guest DEMO end-to-end | PASS |
| Loopback Host enforcement | PASS |
| ZIP/TAR content parity | PASS |
| SHA-256 archive verification | PASS |

## سيناريو إنشاء أول مشرف

شُغّل خادم FarmWeave في عملية مستقلة وبقاعدة بيانات مؤقتة. تحققت العملية من:

1. إرجاع `/api/auth/status` أن الإعداد الأول مطلوب وأن الدور الأول سيكون `SUPERVISOR`.
2. إنشاء الحساب عبر `/api/auth/bootstrap` باستخدام username/password دون حقل token.
3. إرجاع `/api/auth/me` للمستخدم نفسه بدور `SUPERVISOR`.
4. نجاح GET `/api/models/providers` وإرجاع 22 مدخلاً في الكتالوج.
5. رفض محاولة إنشاء حساب أول ثانٍ بكود `bootstrap_already_completed`.
6. رفض طلب تسجيل أول حساب عند إرسال Host غير loopback.
7. عدم إنشاء `bootstrap-token.txt`.

## التوافق مع قواعد البيانات السابقة

تقوم `prepare_bootstrap` عند بدء التشغيل بإبطال سجل `auth_bootstrap` القديم وحذف ملف الرمز القديم. لا يوجد تغيير في Schema؛ قاعدة v13 تبقى كما هي. اختبرنا وجود سجل قديم منتهي الصلاحية، ثم نجح إنشاء أول مشرف دون رمز.

## قيود لم يجر التحقق منها

- لم يُجر اختبار واجهة Chromium مرئي على جهاز المستخدم.
- لم يُختبر DPAPI على Windows فعلياً في بيئة البناء؛ هذا الإصدار لا يغيّر مخزن مفاتيح المزودين.
- لم تُستخدم مفاتيح مزودي AI حقيقية.
- لم يُتصل بأي روبوت أو حساس مادي.

## خلاصة

إصلاح الإعداد الأول تم اختباره على مستوى AuthManager وWSGI وHTTP process منفصل، بما في ذلك قاعدة بيانات ذات رمز قديم منتهي الصلاحية. أول حساب محلي يصبح مشرفاً، ولا يمكن إنشاء أول حساب ثانٍ، وتبقى قيود localhost وRBAC فعالة.
