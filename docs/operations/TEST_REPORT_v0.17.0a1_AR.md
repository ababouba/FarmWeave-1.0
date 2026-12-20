# تقرير الاختبار — FarmWeave v0.17.0a1

**التاريخ:** 18 ديسمبر 2026  
**الأساس:** FarmWeave v0.16.1-recovery  
**النطاق:** Benchmark اصطناعي، وتحصين مدخلات مولّد النية ووكيل جودة الملاحظة.

## 1. نتائج Benchmark

الأمر:

```bash
python -m app.evaluation.mission_gate_benchmark
```

| المقياس | النتيجة |
|---|---:|
| scenario count | 25 |
| invalid / blocked cases | 21 |
| monolithic reference fixture agreement | 1.0000 |
| multi-agent fixture agreement | 1.0000 |
| intent-only triggers on BLOCKED cases | 9 |
| intent-only input exceptions | 0 |
| monolithic false accepts | 0 |
| multi-agent false accepts | 0 |
| multi-agent vs reference mismatches | 0 |
| multi-agent actuation authority violations | 0 |
| human approval boundary violations | 0 |
| required-agent failure scenarios | 0 |

## 2. اختبارات Python

شُغلت جميع ملفات `test_*.py` عبر ثلاث دفعات `unittest`:

| الدفعة | النطاق | الاختبارات |
|---|---|---:|
| 1 | Multi-agent, services, benchmark regression | 82 |
| 2 | Agent chat/collaboration/REST, RBAC, backup, contracts, migrations, demo, evidence, HTTP | 157 |
| 3 | Maintenance, model gateway/providers, NEXUS bridge, robot/sensor registries, settings, state machine, WSGI | 94 |
| **الإجمالي** | **كل ملفات Python الاختبارية في الحزمة** | **333 passed** |

الأوامر التفصيلية هي مجموعات أسماء الاختبار في مجلد `tests`; ويمكن إعادة تشغيلها باستخدام `python -m unittest <test_module> ...`.

شملت اختبارات التعديل الجديد:

```bash
python -m unittest tests.test_mission_gate_benchmark -v
```

النتيجة: **9/9 passed**.

كما اجتاز `python -m compileall -q app tools run.py` فحص الترجمة البرمجية. أضيف اختبار لعدد صحيح اعتباطي الضخامة (`10**1000`) للتأكد من رفض قيم freshness والقياس خارج المجال دون `OverflowError` أو فشل وكيل مطلوب.

## 3. الواجهة والتحقق المحلي

```bash
node --test tests/frontend-smoke.mjs
python tools/verify_local_demo.py
```

النتيجة: **75/75 frontend smoke tests passed**، و**Local demo verification: PASS**. اختبار الواجهة يتحقق من علامة الإصدار الحالية `0.17.0a1`. فحص العرض المحلي يستخدم قاعدة بيانات مؤقتة ومحاكياً، ولا يتصل بأجهزة حقيقية.

## 4. ملاحظة تشغيل الاختبارات

تجاوز أمر التشغيل الشامل `python -m unittest discover -s tests -p 'test_*.py'` حد الوقت في إحدى المحاولات قرب نهاية المجموعة، كما تجاوز `pytest -q` حد الوقت في تشغيل واحد دون إظهار assertion محدد فاشل. لذلك شُغلت **كل ملفات الاختبار** في ثلاث دفعات مستقلة، واكتملت الدفعات الثلاث بنتيجة 333/333 دون فشل. نحتفظ بهذه الملاحظة بدلاً من الادعاء أن أمر pytest شامل واحد اكتمل.

## 5. ما لا تثبته النتائج

- الـBenchmark synthetic software-contract only؛ لا يوجد ground truth زراعي أو بيانات حقلية.
- اتفاق الفريق والمرجع الأحادي يعني parity على القواعد المرمزة؛ لا يثبت تفوق Multi-Agent.
- لم تستخدم نماذج API فعلية أو NEXUS منشوراً أو قاعدة PostgreSQL حية.
- لم يتصل الاختبار بروبوت أو حساس أو شبكة OT، ولم يختبر E-stop أو Safety PLC.
- لا يوجد اختبار Chromium حقيقي أو تدقيق أمني خارجي أو قبول ميداني.

## 6. الحالة

**Pre-release engineering increment.** صالح لتجربة الأداة محلياً ومراجعة الشيفرة، وليس قبول MVP ميداني أو production-ready.
