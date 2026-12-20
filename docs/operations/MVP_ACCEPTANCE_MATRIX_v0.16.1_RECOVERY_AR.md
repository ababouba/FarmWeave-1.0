# مصفوفة قبول MVP — FarmWeave 0.16.1-recovery

## قرار القبول

**NOT ACCEPTED — MVP ميداني غير مكتمل.** البناء الحالي يثبت أساساً برمجياً محلياً ومحاكاة، لكنه لا يثبت اتصالاً فعلياً مع مستشعر وروبوت أو نتيجة زراعية ميدانية.

| بوابة القبول | الوضع الحالي | المطلوب للقبول | الحالة |
|---|---|---|---|
| FarmWeave Core / Mission Lifecycle | مهام وسجلات واقتراحات وموافقات وأوامر وأحداث في المجال المحاكى | تنفيذ السيناريو نفسه على adapter فعلي | جزئي |
| Evidence & Claims Ledger | سجلات مصادر وادعاءات وروابط وتعارضات ومراجعة بشرية | ربط source IDs بأدلة observations/mission/device الفعلية والتحقق من مصدرها | منفذ محلياً؛ غير كافٍ ميدانياً |
| GIS / Farm Model | غير مكتمل في التطبيق الحالي | Site/Field/Zone/Row/Path/Geofence ومرجع إحداثيات معلوم | غير مكتمل |
| Sensor physical adapter | simulator وواجهات ingest/registry فقط | جهاز محدد، Driver موثق، identity، calibration، units، clock sync، fault tests | غير مكتمل |
| Robot physical adapter | simulator وعقد adapter وسجل مرشحين فقط | موديل محدد وfirmware/API access رسمي وtask adapter واختبارات توافق | غير مكتمل |
| Local Edge / OT network | تشغيل محلي | Edge node وشبكة محلية مع اختبارات فقد الاتصال والعودة | جزئي/غير مثبت |
| Human operator/supervisor | أدوار محلية وRBAC | إجراءات تشغيل وتدريب وهوية موقع/جهاز | منفذ محلياً فقط |
| Safety independence | Software Dispatch Inhibit وموافقات برمجية | E-stop مادي، interlocks وSafety Controller مستقل ومراجعة مخاطر | غير مكتمل |
| ACK / Telemetry / Outcome | حالات وأحداث محاكاة | ACK وtelemetry من الجهاز ثم تحقق مستقل من النتيجة | محاكاة فقط |
| AI quality | أدوار وتخطيط محدود | Benchmark ومقارنة baseline وقياس factuality/cost/latency | غير مكتمل |
| Security / deployment | حماية محلية أساسية | TLS، device identity، secrets، network segmentation، backup، update/rollback | غير مكتمل |
| Agronomic value | لا يوجد pilot زراعي | خبير/محصول/موسم/منطقة ومؤشرات أثر مقاسة | غير مكتمل |

## الحد الأدنى للقبول الميداني

1. اختيار موقع وزون زراعي واحد بموافقة مالك الموقع.
2. مستشعر فعلي واحد على الأقل مع بروتوكول وبيانات معايرة وهوية ومصدر موثق.
3. روبوت واحد فعلي (الأفضل للمرحلة الأولى منصة أرضية منخفضة المخاطر) مع واجهة مهمة رسمية.
4. مسار استطلاع أو تفتيش فقط؛ لا تشغيل أدوات مؤذية أو رش أو توزيع مواد في أول pilot.
5. فحص جغرافي/منطقة عمل/بطارية/حالة اتصال قبل الإرسال.
6. موافقة بشرية وتسجيل من أصدرها وما الذي وافق عليه.
7. فصل ACK وtelemetry وphysical outcome evidence.
8. فقد اتصال وتجربة حالة `UNKNOWN` دون إعادة إرسال أعمى.
9. E-stop مادي مستقل واختبار توقف/استعادة موثق.
10. تقرير نتيجة يراجعه المشغل والخبير، مع مؤشرات مقارنة بخط أساس يدوي.

## شروط ما قبل نشر عام

قرار ترخيص صريح لـFarmWeave، تدقيق الاعتماديات وSBOM، إزالة بيانات التشغيل والأسرار، threat model، واختبار أمني مستقل. ترخيص Apache-2.0 الخاص بـNEXUS لا يطبق تلقائياً على FarmWeave.
