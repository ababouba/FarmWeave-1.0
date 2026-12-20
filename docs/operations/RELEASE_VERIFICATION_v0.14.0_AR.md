# تقرير التحقق — FarmWeave v0.14.0

## الإصدار والبنية

- Application version: `0.14.0`
- SQLite schema: `14`
- Architecture: Python WSGI modular monolith + SQLite + HTML/CSS/Vanilla JavaScript
- Project scope: local simulator-first MVP; physical deployment not accepted.

## ما تم التحقق منه

- 301 Python tests + 80 subtests عبر ثلاث مجموعات منفصلة: 88/18، 105/58، 108/4.
- 70 JavaScript frontend smoke tests.
- `python -m compileall -q app tests`.
- `python tools/verify_local_demo.py`.
- Dynamic team planner العربية والإنجليزية، الحد الأقصى للأدوار، ومنع التصادم الجزئي للكلمات.
- FarmToolBroker role allowlist ولقطات القراءة المحددة فقط.
- ملكية الذاكرة، حفظها الصريح، حذفها، وعدم مشاركتها بين الحسابات.
- تأكيد الإفصاح قبل تشغيل الفريق، تشغيل المتخصصين، الناقد، المنسق وسجل التشغيل.
- التوجيه المحدود للصور والتحقق من ملكية المرفق والمسار والحجم وSHA-256.
- NEXUS advisory اختياري مع سياق محدود ونتيجة موسومة غير موثوقة.
- ترحيل SQLite v13 إلى v14 واستعادة التشغيلات إلى `INTERRUPTED` دون إعادة تشغيل تلقائية.
- واجهة Agent Studio والترجمات الإنجليزية والصينية المبسطة والعربية.

## حدود التحقق

- لا مفاتيح حقيقية لمزودي النماذج استُخدمت، ولا استدعاءات مدفوعة فعلية.
- لا اتصال حي بخدمة NEXUS المستقلة في بيئة الاختبار.
- لا اختبار مرئي كامل على متصفح Windows الخاص بالمستخدم.
- لا روبوت أو حساس أو E-stop مادي متصل.
- لا توجد إعادة تخطيط ذاتية قائمة على LLM؛ اختيار الفريق حتمي ومقيد.
- لا توجد أدوات كتابة أو تشغيل أو تحكم داخل Tool Broker؛ كل الأدوات الحالية للقراءة فقط.

## توصية التحديث

أوقف الخادم قبل التحديث. خذ نسخة احتياطية من `data/farmweave.sqlite3` ومجلد `data` بالكامل، واحتفظ بملف `.env` ومخزن مفاتيح المزود المشفر. انقل بياناتك إلى الحزمة الجديدة مع مستخدم Windows نفسه عند الاعتماد على DPAPI، ثم شغّل `start_windows.bat`. سيُرحّل Schema تلقائياً إلى v14.
