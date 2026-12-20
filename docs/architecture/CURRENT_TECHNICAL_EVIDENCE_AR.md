# Current Technical Evidence and Reference Register

**تاريخ التحقق المرجعي:** 16 ديسمبر 2026.  
هذا السجل يفرق بين معيار رسمي/وثيقة تقنية، وصف شركة، بحث محكم، واستنتاج/قرار تصميمي. الروابط يجب إعادة فحصها عند التنفيذ، لأن الإصدارات والوصول التجاري والمنتجات تتغير.

## A. بروتوكولات الوكلاء والنماذج

### A1. Agent2Agent (A2A) Protocol
- Official latest released spec surfaced: 1.0.0.
- Purpose: interoperability between independent/possibly opaque AI agents, capability discovery and task/message exchange.
- Appropriate role in FarmWeave: external-agent federation when both sides implement a compatible A2A profile.
- Not: robot motion control, safety system, guarantee of external agent quality or authority.
- Source: https://a2a-protocol.org/v1.0.0/ and https://github.com/a2aproject/A2A/blob/main/docs/specification.md

### A2. Model Context Protocol (MCP)
- Spec release surfaced: 2026-07-28.
- Purpose: model/host to tools/resources/prompts and structured interactions; the 2026-07-28 release described a stateless core, multi-round-trip requests, header routing and authorization hardening.
- Appropriate role: expose approved FarmWeave query/action tools and resources to a model/agent; optionally consume external MCP servers under explicit trust and scopes.
- Not: agent-to-agent federation by itself, generic hardware driver, safety interlock, or motion-control protocol.
- Security: treat tool metadata/outputs and external instructions as untrusted; enforce consent, auth, scopes, token protection and independent tool-side policy.
- Sources: https://blog.modelcontextprotocol.io/posts/2026-07-28/ ; https://github.com/modelcontextprotocol/modelcontextprotocol/tree/main/docs/specification/2026-07-28 ; security considerations: https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/authorization/security-considerations.mdx

### A3. Model Provider APIs
- Use a FarmWeave Model Gateway with providers and capabilities declared explicitly.
- The existence of an API does not prove structured-output, tool-use, streaming, vision, context size, retention, data residency, SLA or equivalent behavior.
- Verify provider documentation, version, privacy terms, pricing, quotas and deprecation at implementation time.

## B. Robotics and fleet integration

### B1. ROS 2 Lyrical Luth
- Official ROS documentation identifies Lyrical Luth as a May 2026 LTS release supported until May 2031.
- It is an option for compatible robots and the reference platform; not a universal requirement for closed OEM products.
- Official source: https://github.com/ros2/ros2_documentation/blob/rolling/source/Releases/Release-Lyrical-Luth.rst

### B2. ros2_control
- ROS 2 control framework provides hardware abstractions/components and controllers for integrating supported robot hardware.
- It can help create plugins/interfaces for sensors, actuators and systems, but a plugin/driver still must be written or supplied for each real device. It does not reveal closed vendor APIs.
- Official docs: https://control.ros.org/lyrical/index.html ; hardware components: https://control.ros.org/lyrical/doc/ros2_control/doc/hardware_components_userdoc.html

### B3. MAVLink
- A lightweight messaging protocol for communicating with compatible autopilots/vehicles; used for telemetry and commands in supported ecosystems.
- Use only when the particular UAV/autopilot officially exposes it and its commands are authorized. Never infer MAVLink support for a commercial agricultural drone just because it is a UAV.
- Official docs: https://mavlink.io/en/

### B4. VDA 5050
- VDA site showed version 3.0.1, December 2026 as the current version at the date of this register. GitHub release notes say 3.0.1 clarifies 3.0.0 based on implementer feedback without introducing new concepts or message structure changes.
- Intended for communication between mobile robots and fleet control; applicable only to devices/providers that adopt it and within their implementation profile.
- It is not a universal standard for tractors, UAV, dairy systems or all agricultural equipment.
- Sources: https://www.vda.de/en/topics/automotive-industry/vda-5050. ; https://github.com/VDA5050/VDA5050/releases

### B5. Open-RMF
- Open source framework for coordinating fleets and shared spaces in suitable deployments; useful to evaluate for indoor facilities/traffic management.
- Not a farm-wide crop/livestock mission orchestrator by itself.
- Source: https://github.com/open-rmf

### B6. OpenRobOps
- Its project authors announced OpenRobOps 1.0 on 15 September 2026 as a self-hostable vendor-agnostic robot fleet operations platform with Apache 2.0 licensing.
- This is a vendor/project announcement. Treat as a candidate to evaluate, not independent proof of production suitability for agriculture and not a mandatory FarmWeave dependency.
- Source: https://openrobops.org/blog/openrobops-v1 ; project: https://github.com/OpenRobOps

## C. Agricultural machinery and data interoperability

### C1. ISO 11783 / ISOBUS
- ISO 11783-10:2015 is a part of the ISOBUS series dealing with task controller and farm management system data interchange; ISO page should be checked for current status at implementation.
- It concerns compatible tractor/implement/task-controller interactions, not every agricultural robot.
- Source: https://www.iso.org/standard/61581.html

### C2. AEF ISOBUS Database
- AEF provides a database to check compatibility/functions of particular ISOBUS tractor/terminal/implement combinations.
- Presence of ISO 11783 alone does not guarantee every function or combination works.
- Source: https://www.aef-online.org/products/aef-isobus-database.html

### C3. AgGateway ADAPT 2.0
- Open agricultural data model/format work for farm operation data and interchange, useful for mapping field, crop, machine, operation and application data.
- Not a low-level machine-control protocol.
- Source: https://adaptstandard.org/

### C4. OGC SensorThings API 2.0
- OGC announced publication 30 November 2026; the standard supports geospatially enabled sensing data interoperability and HTTP/MQTT bindings.
- It standardizes data access/semantics for observation systems; it does not provide a driver for every physical sensor or replace calibration/electrical interface work.
- Sources: https://www.ogc.org/announcement/sensorthings-api-version-2-0-standard/ ; normative document https://docs.ogc.org/is/23-019/23-019.html

### C5. MQTT 5
- Messaging protocol useful for publish/subscribe telemetry and events where devices/gateways support it.
- MQTT does not define agricultural domain semantics, safety rules or command authority.
- Specification: https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html

### C6. OPC UA / Modbus / CAN / serial
- Appropriate in some industrial/farm installations, but the existence of the protocol is not enough. Require correct address/register/variable map, units, timing, access rights, device firmware and safety evaluation.
- OPC UA: https://opcfoundation.org/about/opc-technologies/opc-ua/ ; Modbus: https://www.modbus.org/specs.php ; CAN: https://www.can-cia.org/can-knowledge

## D. Farm data/management systems

### D1. farmOS
- Open-source farm management record system with API. Useful as a record/domain data integration target, not as a substitute for heterogeneous robot fleet orchestration or real-time machine control.
- Source: https://farmos.org/development/api/

### D2. OEM APIs
- John Deere AEMP API can expose equipment telemetry/management data for supported equipment and accounts. Its documented purpose does not imply remote driving or arbitrary low-level control.
- Verify current data scopes, refresh rates, access approval, region, commercial terms and rate limits.
- Source: https://developer.deere.com/dev-docs/aemp

### D3. Lely API
- Lely Cloud API integration is relevant to dairy data integration. Feature availability, event mechanisms and permissions are vendor-specific; do not assume push events or control scopes not documented for the selected product/API.
- Source: https://api-integration.lely.com/index.html

## E. Real equipment categories cited in the source farm concept

### E1. DJI Agras
- Agricultural UAV product family for spraying/spreading and related tasks, with model-specific payloads, region availability, operating restrictions and interface limits.
- Do not generalize specifications across T50/T100 or assume open control interface.
- T100 official page: https://ag.dji.com/t100

### E2. John Deere autonomous machinery
- Company has announced autonomous machinery using sensors/AI/vision in selected applications; availability and operation are model-, market- and field-condition-specific.
- Source: https://www.deere.com/en/our-company/news-and-announcements/news-releases/2025/technology/autonomous-machines-and-technology/

### E3. FarmDroid FD20
- Commercial autonomous seeding/weeding platform using RTK/positioned crop rows; its capability is crop/operating-condition-specific. Do not misdescribe it as generic camera-based plant recognition.
- Source: https://farmdroid.com/products/farmdroid-fd20/ and FAQ https://farmdroid.com/faq/

### E4. Carbon Robotics LaserWeeder
- Laser-based weed control product associated with tractor-mounted implement configurations; do not classify it as an autonomous mobile UGV.
- Source: https://carbonrobotics.com/laserweeder

### E5. Burro
- Autonomous mobile platforms for transport/assistance in agricultural environments; payload, intended use and attachment/control permissions must be checked for the exact model.
- Source: https://docs.burro.ai/robot-platforms/burro-grande-44/introduction/intended-use

### E6. Naïo OZ/TED and product status
- Specialized agricultural robots for particular crop/row operations. Re-check current product availability, support and parts at procurement time.
- Product pages: https://www.naio-technologies.com/en/oz-robot/ ; https://www.naio-technologies.com/en/ted-robot/ . Historical source says ORIO and JO support/production/sales stopped in 2026; do not include as new procurement without re-verifying.

### E7. Lely dairy systems
- Astronaut (milking), Vector (feeding), Juno (feed pushing), Discovery Collector (manure cleaning) are specialized OEM systems with their own controllers and software.
- Integration scope depends on Lely API/product agreement; do not assume direct control.
- Sources: https://www.lely.com/solutions/milking/astronaut/ ; https://www.lely.com/solutions/feeding/vector/ ; https://www.lely.com/solutions/feeding/juno/ ; https://www.lely.com/solutions/manure/discovery-collector/

### E8. Poultry automation
- Automatic feeding/drinking/ventilation/lighting/egg collection are established automation categories. Mobile poultry robots are product-specific and not general animal-care robots.
- Octopus XO example: https://www.octopusbiosafety.com/en/faq/xo-en/

### E9. Picking robots
- Research and commercial trials exist for specific crops and orchard geometries; do not assert general autonomous fruit picking is solved. Each crop/variety/trellis/light/weather/quality target requires its own evidence.

## F. Research prior art to preserve

### F1. FORMIGA (2025)
- A fleet management framework for sustainable human-robot collaboration in field robotics. Its field trials are directly relevant to human/robot mission management, networking and operator intervention.
- Source: https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2025.1706910/full
- Use: baseline/prior art. Do not claim human-robot field task orchestration is new.

### F2. CoMuRoS (2026)
- Hierarchical LLM-based task planning/execution for heterogeneous robot teams, with hardware experiments, event-driven replanning and human-robot collaboration.
- Source: https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2026.1843313/full
- Use: compare directly against; do not claim LLM hierarchical multi-robot planning and event replanning as new alone.

### F3. A Unified Topological Representation for Robotic Fleets in Agricultural Applications
- Agricultural field research involving fleet representation, navigation and human/robot harvest context. Full paper must be read during thesis proposal preparation.
- DOI: https://doi.org/10.1002/rob.22494

### F4. AMMO original dossier
- Includes detailed comparative audit with dynamic reconfiguration using embedded LMs, verification-gated mission-state governance, CoMuRoS, mission state, coalition formation, preemption/resumption and UESTC fit.
- Original package is preserved in `08_SOURCE_VAULT/AMMO_UESTC_DOSSIER/`.
- It explicitly does not claim completed PRISMA/global novelty audit.

## G. Open-source project risk and reuse

### G1. Agri-OpenCore / JABAS.AI
- Agri-OpenCore provides open robotics software/hardware resources and records a licensing transition of certain navigation/fleet technology to JABAS.AI. This is a case study showing that open-source modules and commercial spin-outs can have different availability boundaries.
- Sources: https://agri-opencore.org/software-stacks/ ; https://agri-opencore.org/2026/05/jabas-ai-spinout-licence/ ; project https://agri-opencore.org/
- Verify exact licenses per repository/package before reuse.

### G2. OpenRobOps
- Candidate self-hosted fleet operations backend; evaluate features, governance, data model, license, security and fit before adopting.
- Source: https://openrobops.org/blog/openrobops-v1

## H. Safety and security standards

- ISO 18497:2024 series: safety for highly automated agricultural machinery, with distinct parts; exact applicability and current revisions must be checked. https://www.iso.org/standard/82684.html ; https://www.iso.org/standard/82686.html
- ISO 25119 series: safety-related parts of control systems for agricultural machinery. https://www.iso.org/standard/69025.html
- IEC 62443 series: industrial automation and control system security; use relevant parts depending on architecture/site. https://www.iec.ch/standards
- ISO 10218/ISO/TS 15066 may apply to industrial collaborative robot use cases, not blanket farm certification. https://www.iso.org/standard/73933.html
- Aviation/UAV operation requirements must be checked in every operating country; Algeria requires separate regulatory/legal verification before field trials.

## I. Evidence classes

| Class | Meaning | How to present |
|---|---|---|
| E1 | Official normative standard/specification | exact version/date and scope |
| E2 | Official vendor product/API documentation | vendor-stated capability, not independent efficacy |
| E3 | Peer-reviewed paper with physical experiments | describe hardware, sample, setting and limits |
| E4 | Peer-reviewed simulation/SIL/HIL | never call it physical field validation |
| E5 | Project announcement/whitepaper | treat as self-described, verify source/license |
| E6 | Engineering inference/design decision | label as design recommendation, not external fact |
| E7 | Unverified market claim | do not rely on it until verified |

## J. Current technology snapshot — not a permanent lockfile

- ROS 2 Lyrical Luth LTS: May 2026, support to May 2031.
- VDA 5050: v3.0.1, December 2026 according to VDA official page.
- A2A: v1.0.0 latest released version shown in official specification repository.
- MCP: specification 2026-07-28.
- OGC SensorThings API 2.0: published 30 November 2026; normative document publication 4 November 2026 shown in the standard.
- ISOBUS ISO 11783-10:2015: check ISO current status at implementation.
- Always verify latest maintained release before pinning software; this snapshot describes research cutoff, not immutable choices.
