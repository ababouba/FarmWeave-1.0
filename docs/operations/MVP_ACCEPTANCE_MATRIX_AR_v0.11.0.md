# مصفوفة القبول — FarmWeave v0.11.0

| البوابة | الحالة | ما يثبتها | ما ينقص |
|---|---|---|---|
| Agent registry / ten-step DAG | PASS | 215 اختبار Python، سجل خطوات دائم | اختبار حمل متعدد التشغيلات |
| Parallel specialist isolation | PASS | اختبارات التبعيات والسياقات المتوازية | قياس عدائي أوسع لتسرب السياق |
| Visible Agent Studio | PASS — source/smoke | 51 اختبار واجهة، عشرة أدوار وترجمات | Browser click-through تعذر في بيئة التحقق |
| Per-agent model gateway binding | PASS | اختبار regression للمراجعين المحليين مع NEXUS | اتصال بمزود حي |
| NEXUS bridge transport contract | PASS — stub only | HTTP stub، URL allowlist، auth handling، bounded JSON | اتصال بخادم NEXUS حقيقي |
| NEXUS advisory profile | PARTIAL | ملف صلاحيات allowlist وفحص tool executor واختبارات مساعدة | Full typecheck/build وnegative integration against running instance |
| NEXUS live reasoning | NOT TESTED | لا يوجد | مزود حي، credentials، PostgreSQL، end-to-end |
| Agent memory / blackboard | NOT IMPLEMENTED | لا يوجد | تصميم وتنفيذ claims/evidence store |
| Dynamic replanning | NOT IMPLEMENTED | لا يوجد | Planner + bounded loop + policy review |
| General Tool Broker | NOT IMPLEMENTED | لا يوجد | Capability scopes, leases, consent, audit |
| Durable graph resume | PARTIAL | سجل تشغيل وخطوات وأحداث، وحالات interrupted | replay/resume semantics and crash tests |
| A2A/MCP wire protocol | NOT IMPLEMENTED | HTTP service adapter فقط | Protocol compliance and auth/trust tests |
| Physical sensor/robot integration | NOT ACCEPTED | محاكاة فقط | Hardware, OEM docs, drivers, HIL and site safety |
| Physical emergency stop | NOT ACCEPTED | لا يوجد | Independent certified physical safety circuit |

**قرار الإصدار:** صالح للتقييم المحلي والتطوير؛ غير مقبول للنشر الميداني أو التحكم الفيزيائي.
