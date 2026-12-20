# Risk Register and Open Items — FarmWeave

## 1. سجل المخاطر

| ID | الخطر | الأثر | التخفيف المطلوب | حالة الإغلاق |
|---|---|---|---|---|
| R01 | ادعاء Universal Plug-and-Play | فقد الثقة وفشل تكامل | Adapter/driver + acceptance gate + support matrix | سياسة معتمدة؛ إثبات كل جهاز لاحقاً |
| R02 | OEM API مغلق/يتغير/يُلغى | تعطل تكامل | API contract pinning, exit plan, export, fallback | مفتوح حسب المنتج |
| R03 | نموذج/وكيل خارجي غير موثوق | قرار خاطئ أو تسريب/أمر ضار | trust boundary, typed output, least privilege, validation | تصميم معتمد؛ اختبار مطلوب |
| R04 | خلط MCP وA2A وrobot protocol | تصميم غير صحيح | فصل agent-tool / agent-agent / robot-control | أُغلق تصميمياً |
| R05 | بيانات قديمة/متضاربة | قرار غير آمن | freshness budgets, provenance, authority, conflict handling | تصميم معتمد |
| R06 | ACK يفسر كنجاح مادي | إغلاق مهمة قبل تنفيذها | ACK/execution/outcome separation | تصميم معتمد |
| R07 | إعادة أمر non-idempotent بعد timeout | تكرار فعل فيزيائي | UNKNOWN + reconcile before retry | تصميم معتمد؛ اختبار مطلوب |
| R08 | انقطاع الإنترنت/تقسيم الشبكة | فقد التنسيق/تكرار تعيين | edge journal, leases, fencing, local safe behavior | تصميم معتمد؛ اختبار مطلوب |
| R09 | ضعف سلامة الروبوت/المزرعة | إصابة/ضرر | native safety, hazard analysis, interlocks, human stop | مفتوح لكل موقع ومعدة |
| R10 | استخدام مواد زراعية/بيطرية غير مصرح | ضرر صحي/قانوني | authorised professional and label/protocol constraints | مؤجل/محظور في MVP |
| R11 | Biosecurity poultry/livestock | انتقال تلوث | zone segmentation, cleaning, operator procedures | يحتاج domain expert |
| R12 | جمع بيانات العمال/الحيوانات دون حوكمة | انتهاك خصوصية/ثقة | data minimization, consent/legal basis/access control | مفتوح حسب البلد/العميل |
| R13 | تعقيد microservices/agents مبكر | بطء وصيانة صعبة | Modular Monolith; extract when needed | قرار معتمد |
| R14 | بناء بديل لمنصة ناضجة بلا قيمة | هدر الوقت | evaluate reuse and build-vs-integrate ADR | سياسة معتمدة |
| R15 | الاعتماد على مشروع مفتوح/رخصة | توقف صيانة أو تغيير ترخيص | pin versions, license audit, fork/replace plan | مفتوح حسب dependency |
| R16 | عدم توافر farm/test assets | تأخر البحث | secure partner and test access early | مفتوح |
| R17 | novelty overclaim | رفض أكاديمي | systematic full-text prior-art search and baseline | مفتوح |
| R18 | تقنيات زراعية غير مناسبة للمحصول | فشل ميداني | agronomist constraints, pilot crop selection | مفتوح |
| R19 | تكلفة TCO أعلى من العائد | رفض تجاري | per-site cost and ROI pilot | مفتوح |
| R20 | نموذج/Provider replacement changes behavior | regression | evaluation suite and provider profile | تصميم معتمد؛ اختبارات مطلوبة |
| R21 | clock drift / coordinate frame mismatch | بيانات/مسارات مضللة | time sync, frame registry, unit tests | تصميم معتمد؛ تحقق ميداني مطلوب |
| R22 | external agent gets overbroad MCP tools | abuse/exfiltration | separate tools, scopes, approvals, audited execution | تصميم معتمد |

## 2. الديون المفتوحة قبل أول تجربة فيزيائية

1. Inventory actual robot/sensor/machine models, firmware and APIs available to the team.
2. Identify one reference robot with a documented mission/skill interface and safe operating procedure.
3. Identify one sensor with calibration metadata and documented connection.
4. Select Edge hardware and confirm power/network environment.
5. Determine exact command authority for first robot and whether only task-level dispatch is possible.
6. Choose one model provider and one external-agent protocol for the pilot; add substitutes later.
7. Select canonical coordinate/time reference and map survey procedure.
8. Define human roles and approval matrix.
9. Conduct site risk assessment and legal/regulatory checks.
10. Agree agronomic criteria for first crop task with a domain specialist.
11. Decide data ownership, retention, privacy and export policy.
12. Complete open-source and OEM license review.
13. Obtain external farm/lab partner and permissions.

## 3. الديون البحثية

- تحديث systematic review after the AMMO dossier cutoff; search scholarly databases, patents, theses, conference proceedings, technical whitepapers and deployed product reports.
- Full-text compare FORMIGA, CoMuRoS, dynamic reconfiguration, verification-gated mission state, A4S/Multi-3 and agricultural fleet coordination studies.
- Distinguish generic multi-agent task allocation from cross-domain farm mission orchestration.
- Determine if external agent federation is contribution or merely integration engineering.
- Formalize unknown physical outcome and reconciliation semantics.
- Prove capability contract provides measurable benefit vs ad hoc adapters or Asset Administration Shell/OPC UA/ROS abstractions.
- Compare A2A and MCP gateway roles and security in a concrete deployment.

## 4. أسئلة يجب حسمها في التنفيذ، لا في جلسة الاستكشاف

- What exact robot is available?
- Which skills are actually exposed by its SDK?
- What is sensor raw sampling rate and calibration?
- Which messages can be sent while disconnected?
- Does the robot support pause/resume/checkpoint?
- Does the external agent expose A2A or only proprietary REST?
- Can data leave the farm network for model inference?
- What are the site's safety and regulatory restrictions?
- Who signs off agronomic outcomes?

## 5. Stop conditions

لا تحول integration إلى autonomous control إذا كانت الواجهة أو الحقوق أو safety boundary غير مثبتة. لا تنشر feature في الإنتاج إذا فشلت recovery أو access-control tests. لا تذكر novelty في proposal قبل فحص full text. لا تصف تجربة بأنها physical إذا استخدمت simulator فقط.
