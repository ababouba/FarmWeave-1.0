# Release Notes — FarmWeave v0.17.0a1

## الهدف

أول increment من مرحلة تقييم التنسيق متعدد الوكلاء، لا إغلاق كامل لخارطة v0.17.0.

## ما الجديد

- أضيف `app/evaluation/mission_gate_benchmark.py` كمشغل Benchmark محلي قابل لإعادة التشغيل.
- أضيفت 25 حالة اصطناعية versioned لبوابة المسار الحالي `soil_moisture → inspect_zone`، مع توقعات قرار صريحة.
- أضيف مرجع أحادي المرور مستقل لقواعد القبول للمقارنة مع Multi-Agent.
- أضيف قياس لمشغلات النية غير النهائية في الحالات المحظورة، وحدود التنفيذ والموافقة، وأخطاء الوكلاء المطلوبة.
- أضيف تقرير JSON وMarkdown مع بيان القيود وعدم ادعاء نتيجة زراعية أو تفوق معماري.
- حُصّن `InspectionAgent` ضد المدخلات الرقمية المرسلة كسلاسل، Boolean، NaN/Infinity، المجال غير الصالح، وfreshness غير المقبول.
- شُدد `ObservationQualityAgent` لرفض freshness النصي/Boolean، ورفض `quality_flags` غير المطابقة لعقد Sensor Ingress، وفحص كل العناصر المسموح بها حتى 32 بدلاً من أول 30 فقط.
- حُصّنت الفحوص الرقمية ضد الأعداد الصحيحة الاعتباطية الضخامة؛ تُجرى مقارنة المجال قبل التحويل إلى `float` لتجنب `OverflowError`.
- أضيفت حالات اختبار تكشف تجاوز علم جودة مانع في العنصر 32 أو تمرير قائمة malformed/over-limit.
- أضيفت تسع اختبارات regression لمشغل التقييم ونتائجه وحدود السلامة.

## النتائج الاصطناعية الحالية

- 25 حالة؛ 21 حالة محظورة.
- اتفاق المرجع الأحادي ومسار Multi-Agent مع labels الاختبار: 100% لكل منهما.
- اختلاف قرارات المرجع الأحادي والفريق: صفر.
- 9 تشغيلات intent-only على حالات محظورة؛ لا ينتج عنها سلطة تنفيذ.
- false accepts لمسار Multi-Agent: صفر.
- actuation authority violations: صفر.
- human approval violations: صفر.
- required specialist failure scenarios: صفر.

هذه نتائج مطابقة لقواعد البرمجيات ضمن fixture صغير اصطناعي فقط. لا تثبت أفضلية Multi-Agent، أو دقة زراعية، أو سلامة مادية، أو صلاحية ميدانية.

## التشغيل

```bash
python -m app.evaluation.mission_gate_benchmark
python -m unittest tests.test_mission_gate_benchmark -v
```

راجع `docs/evaluation/MISSION_GATE_BENCHMARK_v1_AR.md`.

## خارج الإصدار

لا يوجد تكامل مادي، ولا SensorThings/MQTT/ROS 2/MAVLink driver جديد، ولا نموذج زراعي، ولا استدلال API حي، ولا تغيير في قاعدة البيانات أو واجهة الويب. ما زالت بوابة الدليل `SIMULATED` للمسار الحالي.
