# تحقق حزمة FarmWeave v0.10.0

**تاريخ التحقق:** 17 ديسمبر 2026  
**الإصدار:** 0.10.0  
**عدد الملفات:** 201 ملف في ZIP وTAR.GZ

## سلامة الأرشيف

- فحص CRC لحزمة ZIP: PASS.
- قائمة ملفات ZIP وTAR.GZ: متطابقة (201 ملف).
- بصمة SHA-256 لكل ملف داخلي بين الأرشيفين: متطابقة.
- فُك الأرشيف واختبرت ملفات الإصدار المستخرج، لا مجلد التطوير فقط.
- استُبعدت `.env` وقواعد البيانات المحلية والسجلات وملفات bytecode والبيئات الافتراضية وملفات cache والنسخ الاحتياطية المحلية.

بصمات SHA-256 النهائية موجودة في الملفين المجاورين للتنزيل:

- `FarmWeave_v0.10.0.zip.sha256`
- `FarmWeave_v0.10.0.tar.gz.sha256`

## نتائج اختبار الإصدار المستخرج

| الاختبار | النتيجة |
|---|---:|
| Python مع تحويل ResourceWarning إلى أخطاء | 210 passed + 35 subtests passed |
| JavaScript frontend smoke | 49 passed |
| Python compileall | PASS |
| JavaScript syntax checks | PASS |
| Local HTTP process + SQLite temporary demo | PASS |
| ZIP/TAR payload comparison | PASS — 201 identical files |

اختبار HTTP المستقل أثبت مسار الملاحظة المحاكية → تشغيل DAG بتسع خطوات → سجل التشغيل والأحداث → موافقة بشرية → إرسال إلى المحاكي → أحداث `RUNNING` و`COMPLETED`، كما أثبت منع DEMO من استقبال Heartbeat خارجي وإبطال جلسة الضيف بعد تسجيل الخروج.

## حدود التحقق

- لم يُجر اتصال حي مع OpenAI أو Ollama؛ اختبارات مراجع النموذج تستخدم Fake Gateway.
- لم يتصل FarmWeave بمستشعر أو روبوت أو درون حقيقي.
- لم يُجر اختبار بصري كامل داخل Chromium.
- النجاح هنا يخص أساس البرمجيات المحلية ومسار المحاكاة فقط؛ `PHYSICAL MVP` ما يزال `NOT ACCEPTED`.
