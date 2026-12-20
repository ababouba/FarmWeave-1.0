# مصفوفة قبول الإصدار — FarmWeave v0.11.1

| البند | النتيجة | الدليل / الحد |
|---|---|---|
| فتح Agent Studio من القائمة | PASS — helper behavior | تفويض النقرات من `#sidebar` يغطي كل مجموعات القائمة؛ لم يكتمل اختبار Chromium الحي في بيئة البناء. |
| عرض عشرة أدوار | PASS — source/render tests | اختبارات `renderPage("agents")` الحالية تغطي البطاقات العشر. |
| سجل التشغيل والأحداث | PASS — source/render tests | تغطية الاختبارات السابقة مستمرة. |
| العربية والصينية والإنجليزية | PASS | اختبارات الترجمة الحالية. |
| Model Gateway وOverview navigation handler | PASS — shared helper | تستخدم نفس آلية تفويض النقرات. |
| Database compatibility | PASS | لا تغيير في المخطط. |
| Multi-Agent execution | UNCHANGED | سلوك v0.11.0؛ هذا الإصدار لا يضيف وكلاء أو صلاحيات تشغيل. |
| Physical integration | NOT ACCEPTED | لا يوجد اختبار حقل أو اتصال مادي. |

**الخلاصة:** إصلاح تنقل محدد. لا يغيّر مستوى قبول Multi-Agent أو Physical MVP.
