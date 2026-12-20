import { t, getLanguage, statusLabel, assetTypeLabel } from "./i18n.js";

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);

function dateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return esc(value);
  const locale = getLanguage() === "zh-CN" ? "zh-CN" : getLanguage() === "ar" ? "ar" : "en-GB";
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function badge(status, extra = "") {
  const good = ["READY", "READY_SIMULATED", "COMPLETED", "ACCEPTED", "SIMULATED", "OPERATOR_REVIEWED", "HUMAN_REVIEWED", "REVIEWED_SUPPORTED"];
  const warning = ["UNREVIEWED", "OPEN", "WORKING_A", "WORKING_B", "INCOMPARABLE", "WAITING_APPROVAL", "PROPOSED", "VALIDATING", "RESERVED", "DISPATCHED", "RUNNING", "VERIFYING", "NOT_CONNECTED", "READ_ONLY_UNVERIFIED", "EXTERNAL_REPORTED", "MANUAL_ONLY", "IN_REVIEW", "READY_FOR_REVIEW", "SIMULATOR_ONLY", "REGISTERED_UNVERIFIED", "INTERRUPTED", "SUCCEEDED"];
  const danger = ["FAILED", "UNKNOWN", "BLOCKED", "CANCELLED", "EXPIRED", "REJECTED", "REVIEWED_UNSUPPORTED"];
  const tone = good.includes(status) ? "good" : warning.includes(status) ? "warning" : danger.includes(status) ? "danger" : "neutral";
  return `<span class="status-badge ${tone} ${extra}">${esc(statusLabel(status))}</span>`;
}

function pageHeading(eyebrow, title, subtitle, actions = "") {
  return `<div class="page-heading"><div><div class="eyebrow">${esc(eyebrow)}</div><h1 class="page-title">${esc(title)}</h1><p class="page-subtitle">${esc(subtitle)}</p></div><div class="heading-actions">${actions}</div></div>`;
}

function button(action, label, extraClass = "", id = "", attrs = "") {
  return `<button type="button" class="btn ${extraClass}" data-action="${esc(action)}" ${id ? `data-id="${esc(id)}"` : ""} ${attrs}>${esc(label)}</button>`;
}

function overviewPage(state) {
  const data = state.overview || {};
  const assets = state.assets || [];
  const missions = data.recent_missions || [];
  const activity = data.recent_activity || [];
  const readyAssets = assets.filter((asset) => ["READY_SIMULATED", "READY"].includes(asset.status));
  const actions = `${button("new-reading", t("captureReading"), "btn-secondary")}${button("go-missions", t("reviewMissions"), "")}`;
  return `${pageHeading(t("eyebrowOperations"), t("overviewTitle"), t("overviewSubtitle"), actions)}
    <div class="demo-banner"><div class="demo-banner-symbol">i</div><div><strong>${t("demoNoticeTitle")}</strong><p>${t("demoNoticeText")}</p></div></div>
    <div class="kpi-grid">
      ${kpi(t("kpiAssets"), data.assets_total ?? 0, `${data.simulated_assets ?? 0} ${t("simulated").toLowerCase()}`)}
      ${kpi(t("kpiPending"), data.pending_approvals ?? 0, t("approvalRequired"))}
      ${kpi(t("kpiActive"), data.active_missions ?? 0, t("missionFlowSub"))}
      ${kpi(t("kpiCompleted"), data.completed_missions ?? 0, t("simulatorConfirmed"))}
    </div>
    <div class="content-grid">
      <section class="panel">
        <div class="panel-head"><div><h2 class="panel-title">${t("missionFlow")}</h2><p class="panel-subtitle">${t("missionFlowSub")}</p></div>${badge("SIMULATED")}</div>
        <div class="panel-body"><div class="flow-steps">
          ${flowStep("01", t("navObservations"), "Sensor Connect")}
          ${flowStep("02", t("navAgents"), "ADVISORY")}
          ${flowStep("03", t("approvalRequired"), "HUMAN GATE")}
          ${flowStep("04", t("dispatch"), "Robot Connect")}
          ${flowStep("05", t("executionEvidence"), "AUDIT")}
        </div><div class="boundary-note"><strong>${t("assetBoundary")}</strong><p>${t("agentBoundaryText")}</p></div></div>
      </section>
      <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("assetReadiness")}</h2><p class="panel-subtitle">${t("assetReadinessSub")}</p></div>${button("go-assets", t("viewAll"), "btn-secondary btn-small")}</div>
        <div class="panel-body"><div class="asset-mini-list">${assets.slice(0, 4).map((asset) => assetMini(asset)).join("") || empty(t("noAssets"))}</div></div>
      </section>
    </div>
    <div class="content-grid equal">
      <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("recentMissions")}</h2><p class="panel-subtitle">${t("pendingReview")}</p></div>${button("go-missions", t("viewAll"), "btn-secondary btn-small")}</div>
        <div class="panel-body"><div class="mission-mini-list">${missions.slice(0, 4).map((mission) => missionMini(mission)).join("") || empty(t("noMissions"))}</div></div>
      </section>
      <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("recentActivity")}</h2><p class="panel-subtitle">${t("eventHistory")}</p></div>${button("go-activity", t("viewAll"), "btn-secondary btn-small")}</div>
        <div class="panel-body"><div class="activity-list">${activity.slice(0, 4).map((item) => activityRow(item)).join("") || empty(t("noActivity"))}</div></div>
      </section>
    </div>`;
}

function kpi(label, value, note) {
  return `<div class="kpi-card"><div class="kpi-label">${esc(label)}</div><div class="kpi-value">${esc(value)}</div><div class="kpi-note">${esc(note)}</div></div>`;
}

function flowStep(index, label, meta) {
  return `<div class="flow-step"><div class="flow-index">${index}</div><div class="flow-name">${esc(label)}</div><div class="flow-meta">${esc(meta)}</div></div>`;
}

function assetMini(asset) {
  const icon = asset.asset_type === "sensor" ? "⌁" : asset.asset_type === "ground_robot" ? "◇" : "▦";
  return `<div class="asset-mini"><div class="asset-mini-symbol">${icon}</div><div class="asset-mini-copy"><strong>${esc(asset.name)}</strong><span>${esc(asset.id)} · ${esc(asset.integration_mode)}</span></div>${badge(asset.status)}</div>`;
}

function missionMini(mission) {
  return `<div class="mission-mini"><div class="asset-mini-symbol">↗</div><div class="mission-mini-copy"><strong>${esc(mission.title)}</strong><span>${esc(mission.id)} · ${dateTime(mission.updated_at)}</span></div>${badge(mission.status)}</div>`;
}

function activityRow(item) {
  return `<div class="activity-row"><div class="activity-symbol">·</div><div class="activity-copy"><strong>${esc(item.action)}</strong><span>${esc(item.actor_id)} · ${dateTime(item.created_at)}</span></div></div>`;
}

function empty(message) {
  return `<div class="empty-state">${esc(message)}</div>`;
}

function assetsPage(state) {
  const assets = state.assets || [];
  return `${pageHeading(t("navAssets"), t("assetsTitle"), t("assetsSubtitle"), button("register-asset", `＋ ${t("registerAsset")}`, ""))}
    <div class="asset-card-grid">${assets.map((asset) => assetCard(asset)).join("") || empty(t("noAssets"))}</div>
    <div class="boundary-note"><strong>${t("assetBoundary")}</strong><p>${t("assetBoundaryText")}</p></div>`;
}

function assetCard(asset) {
  const symbol = asset.asset_type === "sensor" ? "⌁" : asset.asset_type === "ground_robot" ? "◇" : asset.asset_type === "uav" ? "△" : "▦";
  const mode = asset.integration_mode === "simulator" ? t("integrationSimulator") : t("integrationManual");
  return `<article class="asset-card">
    <div class="asset-card-top"><div class="asset-icon">${symbol}</div>${badge(asset.status)}</div>
    <h3>${esc(asset.name)}</h3><div class="asset-id">${esc(asset.id)}</div>
    <div class="asset-card-meta">
      <div class="meta-line"><span>${t("assetType")}</span><span>${esc(assetTypeLabel(asset.asset_type))}</span></div>
      <div class="meta-line"><span>${t("integration")}</span><span>${esc(mode)}</span></div>
      <div class="meta-line"><span>${t("assetLocation")}</span><span>${esc(asset.location || "—")}</span></div>
      <div class="meta-line"><span>${t("source")}</span><span>${esc(asset.source_label)}</span></div>
    </div>
    <div class="capability-tags">${(asset.capabilities || []).map((cap) => `<span class="capability-tag">${esc(cap)}</span>`).join("")}</div>
  </article>`;
}

function robotConnectPage(state) {
  const data = state.robotConnect || {};
  const adapters = data.adapters || [];
  const integrations = data.integrations || [];
  const assets = data.robot_assets || [];
  const summary = data.summary || {};
  const adapterCards = adapters.map((adapter) => robotAdapterCard(adapter, assets)).join("");
  const integrationCards = integrations.map(robotIntegrationCard).join("");
  const runtimeCards = (data.runtime_adapters || []).map(robotRuntimeAdapterCard).join("");
  const deviceStatuses = data.device_status?.devices || [];
  const deviceRows = deviceStatuses.map(robotDeviceStatusRow).join("");
  const conformanceRows = (data.conformance_runs || []).slice(0, 6).map((run) => `<tr><td>${dateTime(run.created_at)}</td><td>${esc(run.adapter_id)}</td><td>${badge(run.status)}</td><td>${esc(run.checks_passed)} / ${esc(run.checks_total)}</td><td>${run.result?.dispatch_invoked ? t("yes") : t("no")}</td></tr>`).join("");
  return `${pageHeading(t("navRobotConnect"), t("robotConnectTitle"), t("robotConnectSubtitle"), button("register-robot-adapter", `＋ ${t("registerAdapter")}`, ""))}
    <div class="kpi-grid robot-kpi-grid">
      ${kpi(t("adapterRegistry"), summary.adapters_total ?? adapters.length, t("physicalAdaptersOnly"))}
      ${kpi(t("integrations"), summary.integration_records ?? integrations.length, t("allControlDisabled"))}
      ${kpi(t("robotStatusReviewed"), summary.operator_reviewed ?? 0, t("reviewIsNotControl"))}
      ${kpi(t("robotAssetsAvailable"), assets.length, t("assetsAvailableToLink"))}
    </div>
    <div class="warning-card robot-boundary-card"><strong>${t("physicalControlDisabled")}</strong><p>${t("adapterCandidateNote")}</p><p>${t("runtimeRegistryNote")}</p><span class="robot-control-lock">${t("robotNoWrite")}</span></div>
    <section class="robot-connect-section"><div class="section-heading"><div><div class="eyebrow">CONNECT FABRIC / 01</div><h2>${t("adapterRegistry")}</h2></div><span class="section-count">${adapters.length}</span></div>
      <div class="robot-adapter-grid">${adapterCards || empty(t("noAdapters"))}</div>
    </section>
    <section class="robot-connect-section"><div class="section-heading"><div><div class="eyebrow">CONNECT FABRIC / 02</div><h2>${t("integrations")}</h2></div><span class="section-count">${integrations.length}</span></div>
      <div class="robot-integration-list">${integrationCards || empty(t("noIntegrations"))}</div>
    </section>
    <section class="robot-connect-section"><div class="section-heading"><div><div class="eyebrow">CONNECT FABRIC / 03</div><h2>${t("runtimeHealthSection")}</h2></div><span class="section-count">${(data.runtime_adapters || []).length}</span></div>
      <p class="page-subtitle">${t("conformanceReadOnlyNote")}</p><div class="robot-adapter-grid">${runtimeCards || empty(t("noRuntimeAdapters"))}</div>
    </section>
    <section class="robot-connect-section"><div class="section-heading"><div><div class="eyebrow">CONNECT FABRIC / 04</div><h2>${t("deviceHeartbeatSection")}</h2></div><span class="section-count">${deviceStatuses.length}</span></div>
      <div class="boundary-note"><strong>${t("heartbeatUnverifiedNote")}</strong><p>${t("heartbeatTransportNote")}</p></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>${t("assignedAsset")}</th><th>${t("adapterRegistry")}</th><th>${t("status")}</th><th>${t("heartbeatAge")}</th><th>${t("lastHeartbeat")}</th></tr></thead><tbody>${deviceRows || `<tr><td colspan="5">${t("noHeartbeatIntegrations")}</td></tr>`}</tbody></table></div>
    </section>
    <section class="robot-connect-section"><div class="section-heading"><div><div class="eyebrow">CONNECT FABRIC / 05</div><h2>${t("conformanceHistory")}</h2></div><span class="section-count">${(data.conformance_runs || []).length}</span></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>${t("timestamp")}</th><th>${t("adapter")}</th><th>${t("status")}</th><th>${t("checksPassed")}</th><th>${t("dispatchInvoked")}</th></tr></thead><tbody>${conformanceRows || `<tr><td colspan="5">${t("noConformanceRuns")}</td></tr>`}</tbody></table></div>
    </section>
    <div class="boundary-note"><strong>${t("acceptanceGate")}</strong><p>${t("robotGateSummary")}</p></div>`;
}

function robotRuntimeAdapterCard(adapter) {
  const health = adapter.health || {};
  return `<article class="robot-adapter-card"><div class="robot-adapter-top"><span class="robot-protocol-mark">${esc(adapter.execution_mode || "RUNTIME")}</span>${badge(adapter.runtime_status || "UNKNOWN")}</div>
    <h3>${esc(adapter.adapter_id)}</h3><div class="robot-adapter-id">${esc(adapter.asset_id)} · v${esc(adapter.adapter_version)}</div>
    <div class="robot-meta-list"><div class="meta-line"><span>${t("connectionState")}</span><strong>${esc(health.connection_state || "UNKNOWN")}</strong></div>
    <div class="meta-line"><span>${t("evidenceClass")}</span><strong>${esc(health.evidence_class || "NONE")}</strong></div>
    <div class="meta-line"><span>${t("physicalDeviceVerified")}</span><strong>${t("no")}</strong></div></div>
    <div class="capability-tags">${(adapter.capabilities || []).map((item) => `<span class="capability-tag">${esc(item)}</span>`).join("")}</div>
    <div class="robot-card-actions">${button("run-adapter-conformance", t("runConformance"), "btn-secondary btn-small", adapter.adapter_id)}</div>
    <div class="robot-mini-note">${t("conformanceNoExecution")}</div></article>`;
}

function robotDeviceStatusRow(device) {
  const labelKey = ({ NO_HEARTBEAT: "livenessNoHeartbeat", STALE_REPORT: "livenessStale", RECENT_REPORT_ONLINE: "livenessReportedOnline", RECENT_REPORT_DEGRADED: "livenessReportedDegraded", RECENT_REPORT_OFFLINE: "livenessReportedOffline" })[device.liveness] || "unknown";
  const age = device.age_seconds == null ? "—" : `${Number(device.age_seconds).toFixed(1)}s`;
  return `<tr><td><span class="table-primary">${esc(device.asset_name)}</span><span class="table-secondary">${esc(device.asset_id)}</span></td><td>${esc(device.adapter_name)}<span class="table-secondary">${esc(device.protocol_family)}</span></td><td>${badge(t(labelKey))}</td><td>${age}</td><td>${device.last_heartbeat ? dateTime(device.last_heartbeat.received_at) : "—"}</td></tr>`;
}

function robotAdapterCard(adapter, assets) {
  const isSimulator = adapter.adapter_kind === "BUILT_IN_SIMULATOR";
  const protocolLabel = {
    ROS2: "ROS 2", MAVLINK: "MAVLink", VDA5050: "VDA 5050", ISOBUS: "ISOBUS / ISO 11783",
    OEM_API: "OEM API / SDK", OPC_UA: "OPC UA", MODBUS: "Modbus", CAN: "CAN / CANopen",
    SERIAL: "Serial", MQTT: "MQTT", CUSTOM: "Custom", SIMULATOR: "Simulator",
  }[adapter.protocol_family] || adapter.protocol_family;
  return `<article class="robot-adapter-card">
    <div class="robot-adapter-top"><span class="robot-protocol-mark">${esc(adapter.protocol_family)}</span>${badge(adapter.lifecycle_status)}</div>
    <h3>${esc(adapter.name)}</h3><div class="robot-adapter-id">${esc(adapter.id)} · v${esc(adapter.adapter_version)}</div>
    <div class="robot-meta-list">
      <div class="meta-line"><span>${t("protocolFamily")}</span><strong>${esc(protocolLabel)}</strong></div>
      <div class="meta-line"><span>${t("vendor")}</span><strong>${esc(adapter.vendor || "—")}</strong></div>
      <div class="meta-line"><span>${t("supportStatus")}</span><strong>${esc(adapter.support_status)}</strong></div>
      <div class="meta-line"><span>${t("declaredCapabilities")}</span><strong>${(adapter.declared_capabilities || []).length}</strong></div>
    </div>
    <div class="capability-tags">${(adapter.declared_capabilities || []).map((cap) => `<span class="capability-tag">${esc(cap)}</span>`).join("") || `<span class="table-secondary">${t("none")}</span>`}</div>
    <div class="robot-card-actions">${assets.length ? button("create-robot-integration", t("addIntegration"), "btn-secondary btn-small", adapter.id, `data-adapter-name="${esc(adapter.name)}"`) : `<span class="form-hint">${t("noRobotAssets")}</span>`}</div>
    ${isSimulator ? `<div class="robot-mini-note">${t("robotSimulatorGateNote")}</div>` : ""}
  </article>`;
}

function robotIntegrationCard(integration) {
  const assetName = integration.asset?.name || integration.asset_id;
  const adapterName = integration.adapter?.name || integration.adapter_id;
  const simulator = integration.lifecycle_status === "SIMULATOR_ONLY";
  const progress = `${integration.checks_passed || 0} / ${integration.check_count || 10}`;
  const actions = simulator
    ? `<span class="robot-mini-note">${t("robotSimulatorGateNote")}</span>`
    : `${button("assess-robot-integration", t("assessAdapter"), "btn-secondary btn-small", integration.id)}${integration.lifecycle_status === "READY_FOR_REVIEW" ? `<span data-supervisor-only>${button("review-robot-integration", t("reviewAssessment"), "btn-moss btn-small", integration.id)}</span>` : ""}`;
  return `<article class="robot-integration-card">
    <div class="robot-integration-main"><div><div class="eyebrow">${t("assignedAsset")}</div><h3>${esc(assetName)}</h3><span class="robot-adapter-id">${esc(integration.asset_id)}</span></div><div class="robot-integration-status">${badge(integration.lifecycle_status)}</div></div>
    <div class="robot-integration-meta"><div><span>${t("adapterRegistry")}</span><strong>${esc(adapterName)}</strong></div><div><span>${t("assessmentProgress")}</span><strong>${simulator ? "—" : progress}</strong></div><div><span>${t("permissions")}</span><strong>${esc(integration.control_scope)}</strong></div></div>
    <div class="robot-integration-footer">${actions}</div>
    ${integration.review_reason ? `<p class="robot-mini-note">${t("reviewReason")}: ${esc(integration.review_reason)}</p>` : ""}
    ${integration.lifecycle_status === "OPERATOR_REVIEWED" ? `<div class="robot-mini-note">${t("robotReviewedNote")}</div>` : ""}
  </article>`;
}

const robotCheckTranslation = {
  identity_firmware_confirmed: "checkIdentity", interface_legal_access_verified: "checkInterface",
  capabilities_operating_domain_documented: "checkCapabilities", read_write_permissions_established: "checkPermissions",
  data_semantics_documented: "checkSemantics", adapter_conformance_tests_passed: "checkConformance",
  authentication_secrets_handled: "checkSecurity", failure_recovery_tested: "checkRecovery",
  safety_boundary_defined: "checkSafety", real_integration_test_passed: "checkRealTest",
};

export function robotAdapterDialog() {
  const protocols = ["ROS2", "MAVLINK", "VDA5050", "ISOBUS", "OEM_API", "OPC_UA", "MODBUS", "CAN", "SERIAL", "MQTT", "CUSTOM"];
  return `<p class="page-subtitle">${t("adapterCandidateNote")}</p><div class="form-grid">
    <div class="form-field full"><label for="robotAdapterName">${t("assetName")}</label><input id="robotAdapterName" maxlength="120" required></div>
    <div class="form-field"><label for="robotProtocol">${t("protocolFamily")}</label><select id="robotProtocol">${protocols.map((value) => `<option value="${value}">${t(`protocol${({ROS2:"Ros2",MAVLINK:"Mavlink",VDA5050:"Vda",ISOBUS:"Isobus",OEM_API:"Oem",OPC_UA:"Opc",MODBUS:"Modbus",CAN:"Can",SERIAL:"Serial",MQTT:"Mqtt",CUSTOM:"Custom"})[value]}`)}</option>`).join("")}</select></div>
    <div class="form-field"><label for="robotAdapterVersion">${t("adapterVersion")}</label><input id="robotAdapterVersion" value="0.1.0" maxlength="40" required></div>
    <div class="form-field"><label for="robotAdapterVendor">${t("vendor")}</label><input id="robotAdapterVendor" maxlength="120"></div>
    <div class="form-field"><label for="robotAdapterSupport">${t("supportStatus")}</label><select id="robotAdapterSupport"><option value="UNASSESSED">${t("supportUnknown")}</option><option value="VENDOR_SUPPORTED">${t("supportVendor")}</option><option value="COMMUNITY">${t("supportCommunity")}</option><option value="INTERNAL_MAINTAINED">${t("supportInternal")}</option><option value="DEPRECATED">${t("supportDeprecated")}</option></select></div>
    <div class="form-field full"><label for="robotAdapterDocs">${t("documentationRef")}</label><input id="robotAdapterDocs" maxlength="300" placeholder="https://… or document identifier"></div>
    <div class="form-field full"><label for="robotAdapterCapabilities">${t("declaredCapabilities")}</label><input id="robotAdapterCapabilities" maxlength="1200" placeholder="inspect_zone, navigate_to_waypoint"><span class="form-hint">${t("capabilityCommaHint")}</span></div>
  </div>`;
}

export function robotIntegrationDialog(adapter, robotAssets) {
  return `<p class="page-subtitle">${t("addIntegration")}: <strong>${esc(adapter?.name || "—")}</strong></p>
    <div class="form-field"><label for="robotAssetSelect">${t("chooseRobotAsset")}</label><select id="robotAssetSelect" required>${(robotAssets || []).map((asset) => `<option value="${esc(asset.id)}">${esc(asset.name)} · ${esc(asset.id)}</option>`).join("")}</select></div>
    <div class="form-field"><label for="robotIntegrationNotes">${t("checkNotes")}</label><textarea id="robotIntegrationNotes" rows="3" maxlength="1000"></textarea></div>
    <div class="boundary-note"><strong>${t("robotNoWrite")}</strong><p>${t("physicalControlDisabled")}</p></div>`;
}

export function robotAssessmentDialog(integration) {
  const evidenceOptions = ["NONE", "DOCUMENTARY", "CONFORMANCE_TEST", "SECURITY_TEST", "FAULT_TEST", "SAFETY_REVIEW", "VENDOR_SANDBOX", "HARDWARE_IN_LOOP", "FIELD_PILOT", "PRODUCTION"];
  const evidenceLabelKey = { NONE:"evidenceNone", DOCUMENTARY:"evidenceDocumentary", CONFORMANCE_TEST:"evidenceConformance", SECURITY_TEST:"evidenceSecurity", FAULT_TEST:"evidenceFault", SAFETY_REVIEW:"evidenceSafety", VENDOR_SANDBOX:"evidenceVendorSandbox", HARDWARE_IN_LOOP:"evidenceHil", FIELD_PILOT:"evidenceFieldPilot", PRODUCTION:"evidenceProduction", SIMULATED:"evidenceSimulated" };
  const checks = integration.checks || [];
  return `<p class="page-subtitle">${esc(integration.asset?.name || integration.asset_id)} · ${esc(integration.adapter?.name || integration.adapter_id)}</p>
    <div class="boundary-note"><strong>${t("physicalControlDisabled")}</strong><p>${t("robotReviewedNote")}</p></div>
    <div class="robot-assessment-list">${checks.map((check) => `<section class="robot-check-row" data-check-key="${esc(check.check_key)}">
      <h4>${t(robotCheckTranslation[check.check_key] || "checkStatus")}</h4>
      <div class="robot-check-fields">
        <div class="form-field"><label>${t("checkStatus")}</label><select data-check-status>${[["NOT_ASSESSED","checkNotAssessed"],["PASS","checkPass"],["FAIL","checkFail"]].map(([v,k]) => `<option value="${v}" ${check.status===v?"selected":""}>${t(k)}</option>`).join("")}</select></div>
        <div class="form-field"><label>${t("evidenceClassLabel")}</label><select data-check-evidence>${evidenceOptions.map((v) => `<option value="${v}" ${check.evidence_class===v?"selected":""}>${t(evidenceLabelKey[v])}</option>`).join("")}</select></div>
        <div class="form-field"><label>${t("evidenceReference")}</label><input data-check-ref maxlength="500" value="${esc(check.evidence_ref)}" placeholder="Document, test report, trace ID…"></div>
        <div class="form-field"><label>${t("checkNotes")}</label><input data-check-notes maxlength="1000" value="${esc(check.notes)}"></div>
      </div></section>`).join("")}</div>`;
}

export function robotReviewDialog(integration) {
  return `<p class="page-subtitle">${esc(integration.asset?.name || integration.asset_id)} · ${esc(integration.adapter?.name || integration.adapter_id)}</p>
    <div class="boundary-note"><strong>${t("robotReviewedNote")}</strong><p>${t("robotNoWrite")}</p></div>
    <div class="form-field"><label for="robotReviewReason">${t("reviewReason")}</label><textarea id="robotReviewReason" rows="4" maxlength="1000" required></textarea></div>`;
}

function observationsPage(state) {
  const observations = state.observations || [];
  const filter = state.observationsFilter || "all";
  const filtered = filter === "all" ? observations : observations.filter((item) => item.evidence_class === filter);
  const tabs = [
    ["all", t("observationFilterAll")],
    ["SIMULATED", t("observationFilterSimulated")],
    ["EXTERNAL_REPORTED", t("observationFilterExternal")],
  ].map(([value, label]) => `<button type="button" class="filter-tab ${filter === value ? "is-active" : ""}" data-action="filter-observations" data-filter="${value}">${esc(label)}</button>`).join("");
  const cards = filtered.map((observation) => observationCard(observation)).join("");
  return `${pageHeading(t("navObservations"), t("observationsTitle"), t("observationsSubtitle"), `${button("ingest-guide", t("sensorIngressGuide"), "btn-secondary")}${button("new-reading", `＋ ${t("generateReading")}`, "")}`)}
    <div class="demo-banner"><div class="demo-banner-symbol">i</div><div><strong>${t("sensorIngressGuide")}</strong><p>${t("sensorIngressIntro")} ${t("sensorIngressTrustNote")}</p></div></div>
    <div class="observation-toolbar"><div class="observation-toolbar-start"><input class="observation-search" id="observationSearch" type="search" placeholder="${esc(t("observationSearchPlaceholder"))}" autocomplete="off"><span class="observation-count" id="observationVisibleCount">${filtered.length} / ${observations.length}</span></div><div class="observation-toolbar-end"><div class="filter-tabs">${tabs}</div></div></div>
    <div id="observationCards">${cards || (observations.length ? "" : empty(t("noObservations")))}</div><div class="empty-state" id="noObservationMatches" hidden>${t("noObservationMatches")}</div>`;
}

function observationCard(observation) {
  const freshness = observation.freshness_seconds == null ? null : observation.freshness_seconds <= 60 ? "FRESH" : "STALE";
  const evidenceClass = observation.evidence_class || "UNKNOWN";
  const flags = (observation.quality_flags || []).map((flag) => `<span class="capability-tag">${esc(flag)}</span>`).join("");
  const provenance = JSON.stringify(observation.provenance || {}, null, 2);
  const searchText = [observation.source_id, observation.quantity, observation.unit, observation.asset_id, observation.id, evidenceClass].join(" ").toLowerCase();
  const calibration = observation.calibration_ref ? esc(observation.calibration_ref) : t("notSupplied");
  return `<article class="observation-card" data-evidence-class="${esc(evidenceClass)}" data-search="${esc(searchText)}">
    <div class="observation-reading"><strong>${esc(Number(observation.value).toFixed(3))}</strong><span>${esc(observation.unit)} · ${esc(observation.quantity)}</span></div>
    <div class="observation-main"><strong>${esc(observation.source_id)}</strong><span>${esc(observation.id)} · ${t("observedAt")}: ${dateTime(observation.observed_at)}</span><span>${t("sourceAsset")}: ${esc(observation.asset_id)} · ${t("receivedAtLabel")}: ${dateTime(observation.received_at)}</span><span>${t("calibration")}: ${calibration} · ${t("freshness")}: ${observation.freshness_seconds?.toFixed(1) ?? "—"}s</span><div class="capability-tags">${flags}</div><details class="observation-provenance"><summary>${t("provenance")}</summary><pre>${esc(provenance)}</pre></details></div>
    <div class="observation-side">${badge(evidenceClass)}${freshness ? badge(freshness) : ""}<div class="observation-actions">${evidenceClass === "SIMULATED" ? button("run-agent", t("runInspectionAgent"), "btn-secondary btn-small", observation.id) : button("run-agent", t("agentRequiresSimulated"), "btn-secondary btn-small", observation.id, "disabled aria-disabled=\"true\"")}</div></div>
  </article>`;
}

export function sensorIngressGuideDialog() {
  const example = {
    external_event_id: "unique-event-id-from-source",
    source_id: "your-sensor-or-bridge-id",
    asset_id: "REGISTERED_SENSOR_ASSET_ID",
    observed_at: "2026-12-16T08:30:00Z",
    quantity: "soil_moisture",
    value: 0.31,
    unit: "m3/m3",
    calibration_ref: null,
    quality_flags: [],
    provenance: { driver: "your-adapter", version: "0.1.0" },
    schema_version: "1.0.0",
  };
  return `<p class="page-subtitle">${t("sensorIngressIntro")}</p><div class="boundary-note"><strong>${t("sensorIngressEndpoint")}</strong><p><code>POST http://127.0.0.1:8765/api/sensor-connect/observations</code></p></div><div class="boundary-note"><strong>${t("sensorIngressAssetNote")}</strong><p>${t("sensorIngressTrustNote")}</p></div><pre class="model-output">${esc(JSON.stringify(example, null, 2))}</pre><p class="form-hint">The server creates observation_id and received_at, forces evidence_class=EXTERNAL_REPORTED, and deduplicates with (source_id, external_event_id).</p>`;
}

function missionsPage(state) {
  const missions = state.missions || [];
  const filter = state.missionsFilter || "all";
  const filtered = filter === "pending"
    ? missions.filter((m) => m.status === "WAITING_APPROVAL")
    : filter === "unknown"
      ? missions.filter((m) => m.status === "UNKNOWN")
      : missions;
  const unknownCount = missions.filter((m) => m.status === "UNKNOWN").length;
  const tabs = `<div class="filter-tabs"><button type="button" class="filter-tab ${filter === "pending" ? "is-active" : ""}" data-action="filter-missions" data-filter="pending">${t("pendingReview")}</button><button type="button" class="filter-tab ${filter === "unknown" ? "is-active" : ""}" data-action="filter-missions" data-filter="unknown">${t("needsReconciliation")} ${unknownCount ? `(${unknownCount})` : ""}</button><button type="button" class="filter-tab ${filter === "all" ? "is-active" : ""}" data-action="filter-missions" data-filter="all">${t("allMissions")}</button></div>`;
  const rows = filtered.map((mission) => {
    let actions = button("mission-detail", t("inspect"), "btn-secondary btn-small", mission.id);
    if (mission.status === "WAITING_APPROVAL") {
      actions += `<span data-supervisor-only>${button("approve-mission", t("approve"), "btn-moss btn-small", mission.id)}${button("reject-mission", t("reject"), "btn-danger btn-small", mission.id)}</span>`;
    } else if (mission.status === "READY") {
      actions += button("dispatch-mission", t("dispatch"), "btn-moss btn-small", mission.id);
    } else if (mission.status === "UNKNOWN") {
      actions += button("reconcile-mission", t("reconcileOutcome"), "btn-danger btn-small", mission.id);
    }
    return `<tr><td><span class="table-primary">${esc(mission.title)}</span><span class="table-secondary">${esc(mission.id)}</span></td><td>${badge(mission.status)}</td><td>${esc(mission.asset_name || "—")}</td><td>${esc(mission.observation?.value != null ? `${Number(mission.observation.value).toFixed(2)} ${mission.observation.unit}` : "—")}</td><td>${dateTime(mission.updated_at)}</td><td><div class="table-actions">${actions}</div></td></tr>`;
  }).join("");
  const monitor = state.health?.maintenance_monitor;
  const monitorState = monitor?.state || "NOT_STARTED";
  const monitorLabelKey = ({ RUNNING: "monitorRunning", DEGRADED: "monitorDegraded", STOPPED: "monitorStopped", STOPPING: "monitorStopping", STARTING: "monitorStarting", NOT_STARTED: "monitorNotStarted" })[monitorState] || "monitorNotStarted";
  const monitorHtml = monitor ? `<div class="boundary-note maintenance-monitor"><strong>${t("automaticDeadlineMonitor")}</strong><p>${t(monitorLabelKey)} · ${t("monitorInterval")}: ${esc(monitor.interval_seconds ?? "—")}s · ${t("monitorCycles")}: ${esc(monitor.check_count ?? 0)} · ${t("monitorExpiredTotal")}: ${esc(monitor.total_expired_count ?? 0)}</p><p>${t("monitorLastRun")}: ${dateTime(monitor.last_completed_at)}${monitor.last_duration_ms != null ? ` · ${esc(monitor.last_duration_ms)} ms` : ""}</p>${monitor.last_error ? `<p class="error-text">${esc(monitor.last_error)}</p>` : ""}<p>${t("monitorPolicy")}</p></div>` : "";
  const history = state.maintenanceRuns || { runs: [], summary: {} };
  const historyRows = (history.runs || []).slice(0, 6).map((run) => `<tr><td>${dateTime(run.started_at)}</td><td>${t(run.trigger_source === "MANUAL" ? "triggerManual" : "triggerScheduled")}</td><td>${badge(run.status)}</td><td>${esc(run.expired_count ?? 0)}</td><td>${esc(run.duration_ms ?? 0)} ms</td><td>${esc(run.error_code || "—")}</td></tr>`).join("");
  const historyHtml = `<section class="panel maintenance-history"><div class="panel-head"><h2 class="panel-title">${t("maintenanceHistory")}</h2><span class="table-secondary">${esc(history.summary?.total_runs ?? 0)} ${t("monitorCycles").toLowerCase()}</span></div><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("startedAt")}</th><th>${t("trigger")}</th><th>${t("status")}</th><th>${t("expiredCommandsShort")}</th><th>${t("duration")}</th><th>${t("errorCode")}</th></tr></thead><tbody>${historyRows || `<tr><td colspan="6">${empty(t("noMaintenanceRuns"))}</td></tr>`}</tbody></table></div></section>`;
  return `${pageHeading(t("navMissions"), t("missionsTitle"), t("missionsSubtitle"), button("sweep-expired", t("checkExecutionDeadlines"), "btn-secondary"))}
    ${monitorHtml}
    ${historyHtml}
    <div class="page-toolbar">${tabs}<span class="table-secondary">${missions.length} ${t("allMissions").toLowerCase()}</span></div>
    <section class="panel"><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("mission")}</th><th>${t("status")}</th><th>${t("assignedAsset")}</th><th>${t("sourceObservation")}</th><th>${t("updated")}</th><th>${t("actions")}</th></tr></thead><tbody>${rows || `<tr><td colspan="6">${empty(t("noMissionsYet"))}</td></tr>`}</tbody></table></div></section>`;
}

function agentChatAttachmentHtml(item, pending = false) {
  const remove = pending ? `<button type="button" class="icon-button chat-attachment-remove" data-action="remove-chat-attachment" data-id="${esc(item.id)}" aria-label="Remove attachment">×</button>` : "";
  if (item.media_kind === "IMAGE") {
    return `<div class="chat-attachment-chip">${remove}<a href="${esc(item.url)}" target="_blank" rel="noreferrer"><img src="${esc(item.url)}" alt="${esc(item.original_name)}" loading="lazy"></a><span>${esc(item.original_name)}</span></div>`;
  }
  const transcription = item.transcribed ? `<span class="chat-attachment-state">${t("chatTranscribed")}</span>` : "";
  const transcribe = !item.transcribed ? `<button type="button" class="btn btn-quiet btn-small" data-action="chat-transcribe" data-id="${esc(item.id)}">${t("chatTranscribe")}</button>` : "";
  return `<div class="chat-audio-attachment">${remove}<div class="chat-audio-file"><span class="chat-file-icon">♫</span><div><strong>${esc(item.original_name)}</strong><small>${Math.max(1, Math.round((item.size_bytes || 0) / 1024))} KB · ${esc(item.mime_type || "audio")}</small></div></div><audio controls preload="none" src="${esc(item.url)}"></audio><div class="chat-audio-actions">${transcribe}${transcription}</div></div>`;
}

function agentChatPanel(state) {
  const current = state.agentChatCurrent;
  const profiles = state.agentChatProfiles || [];
  const profileOptions = profiles.map((profile) => `<option value="${esc(profile.key)}"${current?.agent_key === profile.key ? " selected" : ""}>${esc(t(`chatProfile_${profile.key}`) === `chatProfile_${profile.key}` ? profile.name : t(`chatProfile_${profile.key}`))}</option>`).join("");
  const conversations = (state.agentChatConversations || []).map((item) => `<button type="button" class="chat-conversation-item${current?.id === item.id ? " is-active" : ""}" data-action="select-agent-chat" data-id="${esc(item.id)}"><strong>${esc(item.title || t("chatNewConversation"))}</strong><small>${esc(item.profile || item.agent_key)} · ${esc(item.message_count || 0)} ${t("chatMessagesLabel")}</small><time>${dateTime(item.updated_at)}</time></button>`).join("");
  const messages = (current?.messages || []).map((message) => {
    const attachments = (message.attachments || []).map((item) => agentChatAttachmentHtml(item)).join("");
    const status = message.status === "PROVIDER_UNAVAILABLE" ? `<span class="chat-message-warning">${t("chatProviderUnavailable")}</span>` : "";
    const speak = message.role === "assistant" ? `<button type="button" class="btn btn-quiet btn-small" data-action="speak-agent-message" data-id="${esc(message.id)}">◖ ${t("chatReadAloud")}</button>` : "";
    const saveMemory = message.role === "assistant" ? `<button type="button" class="btn btn-quiet btn-small" data-action="save-agent-message-memory" data-id="${esc(message.id)}">＋ ${t("memorySaveButton")}</button>` : "";
    const report = message.metadata?.collaboration_report;
    const teamTrace = report ? `<details class="team-run-trace"><summary>${t("teamRunTrace")} · ${esc(report.specialists_completed || 0)}/${esc(report.specialists_planned || 0)} ${t("teamRunSpecialistsCompleted")}</summary><div class="team-run-trace-grid">${(report.steps || []).map((step) => `<div class="team-run-step"><div><strong>${esc(step.role_name || step.role_key)}</strong><span class="status-pill status-${String(step.status || "unknown").toLowerCase()}">${esc(step.status)}</span></div><small>${esc(step.provider_id || t("teamRunNoProvider"))}${step.model_id ? ` · ${esc(step.model_id)}` : ""} · ${esc(step.duration_ms || 0)} ms</small><small>${t("teamRunTools")}: ${esc((step.tools || []).join(", ") || "—")}</small>${Number(step.result?.input_media?.verified_images || 0) ? `<small>${t("teamRunImageNote", { count: step.result.input_media.verified_images })}</small>` : ""}${step.result?.text ? `<p>${esc(step.result.text).replace(/\n/g, "<br>")}</p>` : step.result?.reason ? `<p>${esc(step.result.reason)}</p>` : step.result?.error_code ? `<p>${esc(step.result.error_code)} · ${esc(step.result.reason || "")}</p>` : ""}</div>`).join("")}</div><p class="team-run-boundary">${t("teamRunAdvisoryOnly")}</p></details>` : "";
    return `<article class="chat-message ${message.role === "assistant" ? "is-assistant" : "is-user"}" data-message-id="${esc(message.id)}"><div class="chat-message-head"><strong>${message.role === "assistant" ? esc(t("chatAssistantLabel")) : esc(t("chatYouLabel"))}</strong><time>${dateTime(message.created_at)}</time></div><div class="chat-message-content">${esc(message.content).replace(/\n/g, "<br>")}</div>${attachments ? `<div class="chat-message-attachments">${attachments}</div>` : ""}${teamTrace}<div class="chat-message-footer">${status}${message.role === "assistant" ? `<span>${esc(message.provider || "advisory")}${message.model ? ` · ${esc(message.model)}` : ""}</span>${speak}${saveMemory}` : ""}</div></article>`;
  }).join("");
  const pending = (state.agentChatDraftAttachments || []).map((item) => agentChatAttachmentHtml(item, true)).join("");
  const busy = Boolean(state.agentChatBusy);
  const model = state.chatModelStatus || state.modelStatus || {};
  const providerState = model.provider === "mock" ? t("chatLocalProvider")
    : model.inference_activated ? t("chatProviderConnected")
      : model.configured ? t("chatProviderNeedsActivation") : t("chatProviderNotConfigured");
  const providerLabel = [model.display_name || model.provider || "Model Gateway", model.model || ""].filter(Boolean).join(" · ");
  const chatNeedsActivation = model.provider === "mock" || (model.provider && !model.inference_activated);
  const activationNoticeText = model.provider === "mock" ? t("chatLocalProviderHelp") : t("chatRemoteProviderUnverified");
  const activationButton = state.user?.role === "SUPERVISOR" ? `<button type="button" class="btn btn-secondary btn-small" data-action="open-model-gateway">${t("openModelGateway")}</button>` : "";
  const mockRouteNotice = chatNeedsActivation ? `<div class="chat-model-activation-notice"><p>${activationNoticeText}</p>${activationButton}</div>` : "";
  const memories = (state.agentChatMemory || []).slice(0, 8);
  const memoryPanel = `<details class="workspace-memory-panel"><summary>✦ ${t("memoryWorkspaceTitle")} (${esc(state.agentChatMemory?.length || 0)})</summary><div class="workspace-memory-list">${memories.map((item) => `<div class="workspace-memory-item"><div><strong>${esc(item.title)}</strong><p>${esc(item.content.slice(0, 260))}${item.content.length > 260 ? "…" : ""}</p><small>${esc((item.tags || []).join(" · ") || t("memoryNoTags"))} · ${esc(item.verification_status)}</small></div><button type="button" class="btn btn-quiet btn-small" data-action="delete-agent-memory" data-id="${esc(item.id)}">${t("memoryDeleteButton")}</button></div>`).join("") || `<p class="muted">${t("memoryEmpty")}</p>`}</div><p class="chat-role-profile-note">${t("memoryUnverifiedNote")}</p></details>`;
  const teamDisabled = !current || busy || state.agentChatTeamBusy || state.user?.role === "DEMO" || !(current?.messages || []).some((item) => item.role === "user");
  return `<section class="panel agent-chat-panel" aria-label="${esc(t("chatTitle"))}">
    <div class="panel-head agent-chat-panel-head"><div><div class="eyebrow">02 / ${t("chatEyebrow")}</div><h2 class="panel-title">${t("chatTitle")}</h2><p class="panel-subtitle">${t("chatIntro")}</p></div><div class="header-actions"><button type="button" class="btn btn-secondary btn-small" data-action="new-agent-chat">＋ ${t("chatNewConversation")}</button><button type="button" class="btn btn-quiet btn-small" data-action="delete-agent-chat" data-id="${esc(current?.id || "")}"${!current ? " disabled" : ""}>${t("chatDeleteConversation")}</button></div></div>
    ${memoryPanel}
    <div class="agent-chat-workspace">
      <aside class="agent-chat-conversation-rail"><div class="chat-rail-title">${t("chatConversations")}</div><div class="chat-conversation-list">${conversations || `<div class="empty-state chat-empty-small">${t("chatNoConversations")}</div>`}</div></aside>
      <div class="agent-chat-main">
        <div class="agent-chat-toolbar"><label for="agentChatAgentSelect">${t("chatChooseAgent")}</label><select id="agentChatAgentSelect"${!current || busy ? " disabled" : ""}>${profileOptions}</select><span class="chat-advisory-badge">${t("advisoryOnly")}</span></div>
        <div class="chat-provider-strip"><span>${t("chatModelGateway")}</span><strong>${esc(providerLabel)}</strong><em>${providerState}</em></div>
        ${mockRouteNotice}
        <div id="agentChatMessages" class="agent-chat-messages" aria-live="polite" aria-relevant="additions text">${messages || `<div class="chat-welcome"><div class="chat-welcome-icon">✳</div><h3>${t("chatWelcomeTitle")}</h3><p>${t("chatWelcomeText")}</p><div class="chat-suggestions"><button type="button" data-action="chat-suggestion" data-prompt="${esc(t("chatSuggestedEvidencePrompt"))}">${t("chatSuggestionEvidence")}</button><button type="button" data-action="chat-suggestion" data-prompt="${esc(t("chatSuggestedRobotPrompt"))}">${t("chatSuggestionRobot")}</button><button type="button" data-action="chat-suggestion" data-prompt="${esc(t("chatSuggestedRiskPrompt"))}">${t("chatSuggestionRisk")}</button></div></div>`}</div>
        <div id="agentChatDrop" class="agent-chat-composer-wrap">
          ${pending ? `<div class="chat-pending-attachments">${pending}</div>` : ""}
          <textarea id="agentChatComposer" rows="3" maxlength="8000" placeholder="${esc(t("chatPlaceholder"))}"${busy || !current ? " disabled" : ""}>${esc(state.agentChatDraft || "")}</textarea>
          <div class="agent-chat-composer-tools"><div class="chat-tools-left">
            <input id="agentChatFileInput" type="file" accept="image/*,audio/*,.m4a" multiple hidden>
            <input id="agentChatCameraInput" type="file" accept="image/*" capture="environment" hidden>
            <button type="button" class="btn btn-quiet btn-small" data-action="chat-camera"${busy || !current ? " disabled" : ""}>▧ ${t("chatTakePhoto")}</button>
            <button type="button" class="btn btn-quiet btn-small" data-action="chat-attach"${busy || !current ? " disabled" : ""}>＋ ${t("chatAttach")}</button>
            <button type="button" class="btn btn-quiet btn-small" data-action="chat-dictate"${busy || !current ? " disabled" : ""}>🎙 ${t("chatDictate")}</button>
            <button type="button" class="btn btn-quiet btn-small${state.agentChatRecording ? " chat-recording-active" : ""}" data-action="chat-record"${busy || !current ? " disabled" : ""}>◉ ${state.agentChatRecording ? t("chatStopRecording") : t("chatRecordAudio")}</button>
          </div><div class="chat-send-actions"><button type="button" class="btn btn-secondary chat-team-button" data-action="run-agent-team-chat"${teamDisabled ? " disabled" : ""}>${state.agentChatTeamBusy ? t("teamRunWorking") : t("teamRunButton")}</button><button type="button" class="btn btn-moss chat-send-button" data-action="send-agent-chat"${busy || !current ? " disabled" : ""}>${busy ? t("chatThinking") : t("chatSend")} ↑</button></div></div>
          <div class="team-run-cost-hint">${state.user?.role === "DEMO" ? t("teamRunDemoBlocked") : t("teamRunCostHint")}</div>
          <div class="chat-composer-foot"><span>${t("chatDropHint")}</span><span>${t("chatPrivacyHint")}</span></div>
        </div>
      </div>
    </div>
    <div class="chat-boundary-note"><span>ⓘ</span><div><p>${t("chatAdvisoryBoundary")}</p><p class="chat-role-profile-note">${t("chatRoleProfileNotice")}</p></div></div>
    ${state.agentChatError ? `<div class="warning-card">${esc(state.agentChatError)}</div>` : ""}
  </section>`;
}

function agentsPage(state) {
  const agents = state.agents || [];
  const runtime = state.agentOrchestration || {};
  const selectedRun = state.selectedAgentRun || runtime.latest_run || null;
  const selectedSteps = selectedRun?.steps || [];
  const stepByKey = Object.fromEntries(selectedSteps.map((step) => [step.step_key, step]));
  const agentById = Object.fromEntries(agents.map((agent) => [agent.id, agent]));
  const agentIds = {
    evidence_quality: "farmweave.agent.observation-quality", sensor_semantics: "farmweave.agent.sensor-semantics",
    capability_match: "farmweave.agent.capability-matcher", inspection_intent: "farmweave.agent.inspection-intent",
    independent_critic: "farmweave.agent.independent-critic", llm_field_analyst: "farmweave.agent.llm-field-analyst",
    llm_challenger: "farmweave.agent.llm-safety-challenger", nexus_advisor: "farmweave.agent.nexus-advisor",
    policy_gate: "farmweave.agent.policy-gate", coordinator: "farmweave.agent.mission-coordinator",
  };
  const latestSimulated = (state.observations || []).find((item) => item.evidence_class === "SIMULATED");
  const agentTestConfigured = Boolean(state.settings?.test_agent_gateway?.configured);
  const testResult = state.agentTestResult ? `<div class="model-output"><strong>${esc(state.agentTestResult.result?.decision || "TEST COMPLETED")}</strong> · ${esc(state.agentTestResult.result?.reason || "")}<br>${t("advisoryOnly")} · ${t("agentCandidateMetadataOnlyTitle")}</div>` : "";
  const waves = [
    { key: "agentWaveEvidence", keys: ["evidence_quality", "sensor_semantics", "capability_match"] },
    { key: "agentWaveReasoning", keys: ["inspection_intent", "independent_critic"] },
    { key: "agentWaveReview", keys: ["llm_field_analyst", "llm_challenger", "nexus_advisor"] },
    { key: "agentWaveGovernance", keys: ["policy_gate", "coordinator"] },
  ];
  const titles = {
    evidence_quality: "Evidence Quality Agent", sensor_semantics: "Sensor Semantics Agent", capability_match: "Capability Matcher",
    inspection_intent: "Inspection Intent Agent", independent_critic: "Independent Critic", llm_field_analyst: "AI Field Analyst",
    llm_challenger: "AI Safety Challenger", nexus_advisor: "NEXUS Advisory Agent", policy_gate: "Deterministic Policy Gate", coordinator: "Mission Coordinator",
  };
  const descriptions = {
    evidence_quality: "Checks evidence class, freshness, quality flags and provenance.",
    sensor_semantics: "Interprets quantity, unit, range and sensor context without inventing agronomic thresholds.",
    capability_match: "Matches declared farm assets and skills against the requested inspection capability.",
    inspection_intent: "Builds a bounded inspection intent from upstream specialist outputs.",
    independent_critic: "Challenges missing evidence, unsupported assumptions and task scope.",
    llm_field_analyst: "Optional model review of field evidence; output is advisory and untrusted.",
    llm_challenger: "Optional model-based safety challenge; cannot approve or control.",
    nexus_advisor: "Optional NEXUS platform review through a read-only advisory profile.",
    policy_gate: "Applies deterministic requirements and blocks unsupported proposals.",
    coordinator: "Packages the accepted proposal for the existing human approval workflow.",
  };
  const dependencies = {
    evidence_quality: "—", sensor_semantics: "—", capability_match: "—",
    inspection_intent: "evidence_quality · sensor_semantics · capability_match",
    independent_critic: "evidence_quality · sensor_semantics · capability_match · inspection_intent",
    llm_field_analyst: "evidence_quality · sensor_semantics · independent_critic",
    llm_challenger: "inspection_intent · independent_critic",
    nexus_advisor: "evidence_quality · sensor_semantics · capability_match · inspection_intent · independent_critic",
    policy_gate: "All specialist reviews", coordinator: "policy_gate · inspection_intent",
  };
  const stepState = (key, agent) => stepByKey[key]?.status || (agent?.state === "READY" ? "READY" : agent?.state || "NOT_REGISTERED");
  const agentCards = waves.map((wave, waveIndex) => {
    const cards = wave.keys.map((key) => {
      const agent = agentById[agentIds[key]];
      const step = stepByKey[key];
      const status = stepState(key, agent);
      const output = step?.output || {};
      const details = [output.summary, output.review_status ? `Review: ${output.review_status}` : "", output.reason, output.recommendation, output.risk_level ? `Risk: ${output.risk_level}` : "", ...(output.issues || []).slice(0, 2), ...(output.uncertainties || []).slice(0, 2), ...(output.risks || []).slice(0, 2), ...(output.missing_evidence || []).slice(0, 2), ...(output.key_findings || []).slice(0, 2)].filter(Boolean).slice(0, 5);
      const provider = agent?.provider || (key.startsWith("llm_") ? "Model Gateway" : key === "nexus_advisor" ? "NEXUS" : "FarmWeave Native");
      const stateLabel = agent?.state || (key.startsWith("llm_") || key === "nexus_advisor" ? "DISABLED_BY_CONFIGURATION" : "READY");
      const isExternal = key === "nexus_advisor";
      const statusHtml = badge(status);
      return `<article class="agent-studio-card ${step?.status === "FAILED" ? "is-failed" : ""}" data-agent-key="${esc(key)}">
        <div class="agent-studio-card-top"><span class="agent-studio-index">${esc(String(waveIndex + 1).padStart(2, "0"))}.${esc(String(wave.keys.indexOf(key) + 1).padStart(2, "0"))}</span>${statusHtml}</div>
        <h3>${esc(t(`agentName_${key}`) === `agentName_${key}` ? titles[key] : t(`agentName_${key}`))}</h3>
        <p class="agent-studio-description">${esc(t(`agentDescription_${key}`) === `agentDescription_${key}` ? descriptions[key] : t(`agentDescription_${key}`))}</p>
        <div class="agent-studio-meta"><span>${t("agentProvider")}</span><strong>${esc(provider)}</strong><span>${t("agentRuntimeState")}</span><strong>${esc(stateLabel)}</strong><span>${t("agentDependsOn")}</span><strong>${esc(dependencies[key])}</strong></div>
        ${details.length ? `<div class="agent-studio-output"><strong>${t("agentLatestOutput")}</strong><p>${esc(details.join(" · "))}</p></div>` : ""}
        <div class="agent-studio-card-footer"><span>${isExternal ? t("agentExternalAdvisory") : key.startsWith("llm_") ? t("agentModelAdvisory") : t("agentNativeCode")}</span><span>${t("advisoryOnly")}</span></div>
      </article>`;
    }).join("");
    return `<section class="agent-wave"><div class="agent-wave-heading"><div><span class="agent-wave-number">${String(waveIndex + 1).padStart(2, "0")}</span><h2>${t(wave.key)}</h2></div><span>${wave.keys.length} ${t("agentsCountLabel")}</span></div><div class="agent-studio-grid">${cards}</div></section>`;
  }).join(`<div class="agent-flow-connector" aria-hidden="true">↓</div>`);
  const recentRuns = runtime.recent_runs || [];
  const historyRows = recentRuns.map((run) => {
    const counts = run.step_counts || {};
    const active = selectedRun?.id === run.id ? " is-selected" : "";
    return `<button type="button" class="agent-run-item${active}" data-action="view-agent-run" data-id="${esc(run.id)}"><span class="agent-run-main"><strong>${esc(run.id)}</strong><small>${esc(run.observation_id || "")}</small></span><span>${badge(run.status)}</span><span class="agent-run-count">${esc(counts.completed ?? 0)}/${esc(counts.total ?? 0)}</span><span class="agent-run-time">${dateTime(run.started_at)}</span></button>`;
  }).join("");
  const coordinator = selectedRun?.summary?.coordinator || {};
  const decision = selectedRun?.decision || selectedRun?.summary?.decision || coordinator.decision || "—";
  const completed = selectedSteps.filter((step) => step.status === "COMPLETED").length;
  const failed = selectedSteps.filter((step) => step.status === "FAILED").length;
  const skipped = selectedSteps.filter((step) => step.status === "SKIPPED").length;
  const modelFindings = [...(coordinator.model_findings || []), ...(coordinator.nexus_review_findings || [])].slice(0, 8);
  const findingsHtml = modelFindings.length ? `<div class="agent-review-findings"><strong>${t("agentReviewFindings")}</strong><ul>${modelFindings.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>` : "";
  const modelReviewWarningHtml = coordinator.model_review_warning || selectedRun?.summary?.model_review_warning
    ? `<div class="warning-card"><strong>${t("modelReviewWarning")}</strong><p>${t("modelReviewWarningText")}</p></div>` : "";
  const reviewerState = coordinator.model_review_state ? t(`modelReviewState_${coordinator.model_review_state}`) : t("modelReviewState_DISABLED_OR_UNAVAILABLE");
  const nexusEnabled = Boolean(runtime.policy?.nexus_enabled);
  const nexusAgent = agents.find((agent) => agent.id === "farmweave.agent.nexus-advisor");
  const nexusStep = stepByKey.nexus_advisor;
  const nexusState = nexusAgent?.state || nexusStep?.status || (nexusEnabled ? "CONFIGURED_NOT_PROBED" : "DISABLED_BY_CONFIGURATION");
  const nexusReview = nexusStep?.output || {};
  const nexusProbeButton = nexusEnabled && state.user?.role === "SUPERVISOR" ? button("probe-nexus", t("nexusProbeButton"), "btn-secondary btn-small") : "";
  const nexusCard = `<section class="panel nexus-studio-card"><div class="panel-head"><div><div class="eyebrow">${t("agentExternalPlatform")}</div><h2 class="panel-title">NEXUS Enterprise AI Agent</h2><p class="panel-subtitle">${t("nexusBridgeSubtitle")}</p></div><div class="header-actions">${badge(nexusState)}${nexusProbeButton}</div></div><div class="panel-body nexus-studio-body"><div class="agent-nexus-status"><div><span>${t("nexusExecutionProfile")}</span><strong>ADVISORY_READ_ONLY</strong></div><div><span>${t("nexusMode")}</span><strong>${esc(runtime.policy?.nexus_mode || "debate")}</strong></div><div><span>${t("nexusEndpointHost")}</span><strong>${esc(runtime.policy?.nexus_base_host || "127.0.0.1")}</strong></div><div><span>${t("nexusConnection")}</span><strong>${runtime.policy?.nexus_connection_verified ? t("serviceReachable") : t("notVerified")}</strong></div></div>${runtime.policy?.nexus_probe_checked_at ? `<p class="table-secondary">${t("nexusLastProbe")}: ${dateTime(runtime.policy.nexus_probe_checked_at)}</p>` : ""}<p class="nexus-studio-note">${t("nexusReadOnlyBoundary")}</p><p class="table-secondary">${t("nexusProbeNotInference")}</p>${nexusReview.nexus_run_id ? `<p class="nexus-studio-result"><strong>${t("nexusRunReference")}:</strong> ${esc(nexusReview.nexus_run_id)} · ${esc(nexusReview.review_status || "REVIEW") } · ${esc(nexusReview.confidence ?? "—")}</p>` : ""}${(nexusReview.risks || []).length ? `<div class="agent-review-findings"><strong>${t("riskLevel")}</strong><ul>${nexusReview.risks.slice(0, 5).map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>` : ""}</div></section>`;
  const latestRun = runtime.latest_run;
  const actionButtons = latestSimulated
    ? button("run-team", t("runFullAgentTeam"), "btn-moss", latestSimulated.id)
    : `<button type="button" class="btn btn-secondary" disabled>${t("noSimulatedObservation")}</button>`;
  const runSummary = `<section class="panel agent-run-summary"><div class="panel-head"><div><h2 class="panel-title">${t("agentRunInspector")}</h2><p class="panel-subtitle">${selectedRun ? esc(selectedRun.id) : t("noAgentRunSelected")}</p></div>${selectedRun ? badge(selectedRun.status) : badge("NOT_STARTED")}</div><div class="panel-body"><p class="agent-runtime-caption">${t("multiAgentRuntimeTitle")} · ${esc(runtime.orchestration_version || "1.1.0")} · ${t("modelReviewState")}: ${esc(reviewerState)}</p>${modelReviewWarningHtml}<div class="agent-run-kpis"><div><span>${t("agentRunDecision")}</span><strong>${esc(decision)}</strong></div><div><span>${t("agentRunSteps")}</span><strong>${esc(selectedSteps.length)}</strong></div><div><span>${t("agentCompletedSteps")}</span><strong>${completed}</strong></div><div><span>${t("agentFailedSkipped")}</span><strong>${failed} / ${skipped}</strong></div></div>${findingsHtml}${selectedSteps.length ? `<div class="agent-step-table-wrap"><table class="data-table agent-step-table"><thead><tr><th>${t("specialistName")}</th><th>${t("agentRole")}</th><th>${t("status")}</th><th>${t("agentDuration")}</th><th>${t("details")}</th></tr></thead><tbody>${selectedSteps.map((step) => { const out = step.output || {}; const text = [out.summary, out.reason, out.review_status, out.recommendation, out.risk_level ? `Risk: ${out.risk_level}` : "", ...(out.issues || []).slice(0, 2), ...(out.uncertainties || []).slice(0, 2), ...(out.risks || []).slice(0, 2), ...(out.missing_evidence || []).slice(0, 2), ...(out.key_findings || []).slice(0, 2)].filter(Boolean).join(" · ") || step.error_message || out.status || "—"; return `<tr><td><strong>${esc(step.step_key)}</strong><div class="table-secondary">${esc(step.agent_id)}</div></td><td>${esc(step.role)}</td><td>${badge(step.status)}</td><td>${esc(step.duration_ms || 0)} ms</td><td>${esc(text)}</td></tr>`; }).join("")}</tbody></table></div>` : `<div class="empty-state">${t("noAgentRunSteps")}</div>`}${(selectedRun?.events || []).length ? `<section class="agent-event-log"><strong>${t("agentEventLog")}</strong><ol>${selectedRun.events.slice(-14).reverse().map((event) => `<li><span>${esc(event.event_type)}</span><small>${esc(event.actor_id || "system")} · ${dateTime(event.occurred_at)}</small></li>`).join("")}</ol></section>` : ""}<p class="table-secondary">${t("agentTracePersistenceNote")}</p></div></section>`;
  const nativeAgents = agents.filter((agent) => agent.trust_status === "BUILT_IN_CODE" || ["DETERMINISTIC", "MULTI_AGENT", "MODEL_ADVISORY"].includes(agent.mode));
  const candidates = agents.filter((agent) => !nativeAgents.includes(agent) && agent.id !== "farmweave.agent.nexus-advisor");
  const modelState = runtime.policy?.model_specialists_enabled_by_configuration ? t("modelSpecialistsConfigured") : t("modelSpecialistsDisabled");
  return `${pageHeading(t("navAgents"), t("agentStudioTitle"), t("agentStudioSubtitle"), `${actionButtons}${button("register-agent-candidate", t("registerAgentCandidate"), "btn-secondary")}`)}
    ${testResult}
    <section class="agent-studio-hero"><div><span class="eyebrow">FARMW EAVE / MULTI-AGENT OPERATIONS</span><h2>${t("agentStudioTeamTitle")}</h2><p>${t("agentStudioTeamIntro")}</p></div><div class="agent-studio-hero-meta"><span>${t("agentOrchestratorVersion")}</span><strong>${esc(runtime.orchestration_version || "1.1.0")}</strong><span>${t("agentMaxParallelism")}</span><strong>${esc(runtime.policy?.max_parallel_agents ?? "—")}</strong><span>${t("agentModelReview")}</span><strong>${esc(modelState)}</strong></div></section>
    ${agentChatPanel(state)}
    <div class="agent-studio-kpis"><div class="agent-studio-kpi"><span>${t("agentsRegistered")}</span><strong>${agents.length}</strong></div><div class="agent-studio-kpi"><span>${t("agentRunHistoryCount")}</span><strong>${recentRuns.length}</strong></div><div class="agent-studio-kpi"><span>${t("agentLatestTeamStatus")}</span><strong>${esc(latestRun?.status || "NOT_RUN")}</strong></div><div class="agent-studio-kpi"><span>${t("agentAuthorityLabel")}</span><strong>${t("advisoryOnly")}</strong></div></div>
    <div class="agent-studio-layout"><div class="agent-studio-main"><section class="agent-flow-section"><div class="agent-section-heading"><div><span class="eyebrow">01 / EXECUTION GRAPH</span><h2>${t("agentTeamTopology")}</h2><p>${t("agentTeamTopologyIntro")}</p></div><span class="agent-topology-version">DAG · 4 ${t("agentWaves")}</span></div>${agentCards}</section>${nexusCard}<div class="content-grid equal agent-support-grid"><section class="panel"><div class="panel-head"><h2 class="panel-title">${t("nativeAgent")}</h2><span class="status-badge good">${nativeAgents.length}</span></div><div class="panel-body agent-summary">${nativeAgents.length ? cardsForAgents(nativeAgents, latestSimulated?.id || "") : empty(t("noNativeAgent"))}</div></section><section class="panel"><div class="panel-head"><h2 class="panel-title">${t("externalAgentCandidates")}</h2><span class="status-badge warning">${candidates.length}</span></div><div class="panel-body agent-summary">${candidates.length ? cardsForAgents(candidates, latestSimulated?.id || "", agentTestConfigured) : empty(t("noAgentCandidates"))}</div></section></div></div><aside class="agent-studio-side"><section class="panel agent-history-panel"><div class="panel-head"><div><h2 class="panel-title">${t("agentRunHistory")}</h2><p class="panel-subtitle">${t("agentRunHistorySubtitle")}</p></div><span class="status-badge neutral">${recentRuns.length}</span></div><div class="agent-run-list">${historyRows || `<div class="empty-state">${t("noMultiAgentRuns")}</div>`}</div></section>${runSummary}<div class="boundary-note"><strong>${t("agentBoundaryTitle")}</strong><p>${t("agentBoundaryText")}</p><p>${t("agentCandidateMetadataOnly")}</p><p>${agentTestConfigured ? "" : t("externalAgentTestSetup")}</p><p>${t("agentNoDeviceAuthority")}</p></div></aside></div>`;
}

function cardsForAgents(agents, observationId, agentTestConfigured = false) {
  return agents.map((agent) => {
    const testAction = agent.mode === "REST_ADAPTER" && observationId && agentTestConfigured
      ? `<button type="button" class="btn btn-secondary" data-action="test-external-agent" data-id="${esc(agent.id)}" data-observation-id="${esc(observationId)}">${t("testExternalAgent")}</button>` : "";
    return `<article class="agent-card"><div class="agent-card-head"><div class="agent-symbol">${["DETERMINISTIC", "MULTI_AGENT"].includes(agent.mode) ? "FW" : "↗"}</div>${badge(agent.state)}</div><h3>${esc(agent.name)}</h3><div class="agent-provider">${esc(agent.provider)} · ${esc(agent.version)} · ${esc(agent.mode)}</div><p>${esc(agent.note || agent.description || "")}</p><div class="agent-meta-grid"><div><span>${t("authority")}</span><strong>${esc(agent.authority)}</strong></div><div><span>${t("permissions")}</span><strong>${esc((agent.permissions || []).join(", ") || t("none"))}</strong></div></div>${agent.declared_capabilities?.length ? `<div class="capability-tags">${agent.declared_capabilities.map((item) => `<span class="capability-tag">${esc(item)}</span>`).join("")}</div>` : ""}<div class="agent-meta-grid"><div><span>${t("agentTrust")}</span><strong>${esc(agent.trust_status || "UNVERIFIED")}</strong></div><div><span>${t("agentConnection")}</span><strong>${agent.connected ? t("connected") : t("notConnected")}</strong></div></div>${agent.documentation_ref ? `<p class="table-secondary">${esc(agent.documentation_ref)}</p>` : ""}${testAction}</article>`;
  }).join("");
}

function capabilitiesPage(state) {
  const data = state.capabilities || {};
  const capabilities = data.capabilities?.definitions || [];
  const skills = data.skills?.definitions || [];
  const runtime = data.runtime_adapters || [];
  const capabilityCards = capabilities.map((item) => `<article class="setting-card"><div class="meta-line"><span>${t("capabilityId")}</span><strong><code>${esc(item.capability_id)}</code></strong></div><h3>${esc(item.title)}</h3><p>${esc(item.description)}</p><div class="setting-row"><span>${t("version")}</span><strong>${esc(item.version)}</strong></div><div class="setting-row"><span>${t("evidenceClass")}</span><strong>${esc(item.evidence_class)}</strong></div><div class="setting-row"><span>${t("executionScope")}</span><strong>${esc(item.execution_scope)}</strong></div></article>`).join("");
  const skillCards = skills.map((item) => `<article class="agent-card"><div class="agent-card-head"><div class="agent-symbol">S</div>${badge(item.runtime_available ? "READY_SIMULATED" : "NOT_CONNECTED")}</div><h3>${esc(item.title)}</h3><div class="agent-provider"><code>${esc(item.skill_id)}</code> · v${esc(item.version)}</div><p>${esc(item.description)}</p><div class="meta-line"><span>${t("requiredCapabilities")}</span></div><div class="capability-tags">${(item.required_capabilities || []).map((cap) => `<span class="capability-tag">${esc(cap)}</span>`).join("")}</div><div class="setting-row"><span>${t("runtimeCompatibility")}</span><strong>${esc((item.runtime_compatible_adapters || []).join(", ") || t("notConnected"))}</strong></div><div class="setting-row"><span>${t("executionScope")}</span><strong>${esc(item.execution_scope)}</strong></div></article>`).join("");
  const runtimeRows = runtime.map((item) => `<tr><td>${esc(item.adapter_id)}</td><td>${esc(item.adapter_version)}</td><td>${esc(item.execution_mode)}</td><td>${esc((item.capabilities || []).join(", "))}</td><td>${badge(item.runtime_status)}</td></tr>`).join("");
  return `${pageHeading(t("navCapabilities"), t("capabilitiesTitle"), t("capabilitiesSubtitle"))}
    <div class="boundary-note"><strong>${t("registryTrustTitle")}</strong><p>${t("registryTrustText")}</p></div>
    <h2 class="section-heading">${t("skillRegistry")}</h2><div class="asset-card-grid">${skillCards || empty(t("noSkills"))}</div>
    <h2 class="section-heading">${t("capabilityDefinitions")}</h2><div class="asset-card-grid">${capabilityCards || empty(t("noCapabilities"))}</div>
    <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("runtimeCapabilityManifest")}</h2><p class="panel-subtitle">${t("runtimeCapabilityManifestSubtitle")}</p></div></div><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("adapter")}</th><th>${t("version")}</th><th>${t("executionMode")}</th><th>${t("capabilities")}</th><th>${t("status")}</th></tr></thead><tbody>${runtimeRows || `<tr><td colspan="5">${empty(t("noRuntimeAdapters"))}</td></tr>`}</tbody></table></div></section>`;
}

function modelsPage(state) {
  const model = state.modelStatus || {};
  const latest = (state.observations || [])[0];
  const catalog = state.modelProviderCatalog || { providers: [], routes: {} };
  const providers = catalog.providers || [];
  const usage = state.modelUsage || { totals: {}, by_provider: [], recent: [] };
  const totals = usage.totals || {};
  const canManage = state.user?.role === "SUPERVISOR";
  const output = state.modelSummary
    ? `<div class="model-output">${esc(state.modelSummary.text)}\n\n${esc(state.modelSummary.provider)} · ${esc(state.modelSummary.model)} · ${t("advisoryOnly")}</div>`
    : `<div class="model-output">${t("modelGatewayIntro")}</div>`;
  const configuredCount = providers.filter((item) => item.configured).length;
  const configurableProviders = providers.filter((item) => item.can_configure);
  const credentialProviderId = state.modelCredentialProvider || "openai";
  const credentialProvider = configurableProviders.find((item) => item.id === credentialProviderId) || configurableProviders[0];
  const credentialOptions = configurableProviders.map((item) => `<option value="${esc(item.id)}" ${credentialProvider?.id === item.id ? "selected" : ""}>${esc(item.name)}</option>`).join("");
  const credentialSourceLabel = (provider) => provider?.credential_source === "LOCAL_VAULT" ? t("modelCredentialStoredVault") : provider?.credential_source === "ENVIRONMENT" ? t("modelCredentialFromEnvironment") : t("modelCredentialNotSet");
  const accessNotice = state.user?.role === "DEMO"
    ? `<div class="boundary-note"><strong>${t("modelDemoLockedTitle")}</strong><p>${t("modelDemoLockedText")}</p></div>`
    : `<div class="boundary-note"><strong>${t("modelSupervisorRequired")}</strong><p>${t("modelRouteReadOnly")}</p></div>`;
  const credentialManager = canManage ? `<section class="panel model-credential-panel" id="modelCredentialPanel">
      <div class="panel-head"><div><h2 class="panel-title">${t("modelCredentialManagerTitle")}</h2><p class="panel-subtitle">${t("modelCredentialManagerSubtitle")}</p></div><span class="provider-state ${credentialProvider?.configured ? "configured" : "not-configured"}">${credentialProvider ? esc(credentialSourceLabel(credentialProvider)) : t("modelCredentialNotSet")}</span></div>
      <div class="model-credential-form">
        <label>${t("modelProviderLabel")}<select class="form-control" id="modelCredentialProvider">${credentialOptions}</select></label>
        <label>${t("modelApiKeyLabel")}<input class="form-control" id="modelCredentialApiKey" type="password" maxlength="8192" autocomplete="new-password" spellcheck="false" placeholder="${credentialProvider?.id === "ollama" ? t("modelApiKeyOptional") : t("modelApiKeyPlaceholder")}" ${credentialProvider?.key_required ? "required" : ""}></label>
        <label class="model-credential-url-field">${t("modelBaseUrlLabel")}<input class="form-control" id="modelCredentialBaseUrl" type="url" maxlength="512" autocomplete="url" placeholder="${esc(credentialProvider?.base_url || t("modelBaseUrlPlaceholder"))}"></label><p class="form-hint">${t("modelBaseUrlHelp")}</p>
        <div class="model-credential-actions"><button type="button" class="btn btn-moss" data-action="save-provider-credential">${t("modelCredentialSave")}</button>${credentialProvider?.has_local_api_key || credentialProvider?.has_base_url_override ? `<button type="button" class="btn btn-danger btn-small" data-action="remove-provider-credential" data-provider="${esc(credentialProvider.id)}">${t("modelCredentialRemove")}</button>` : ""}</div>
      </div>
      <p class="form-hint">${t("modelCredentialNeverShown")} ${t("modelCredentialStorageNote")}</p>
      ${credentialProvider?.id === "custom" ? `<div class="boundary-note"><strong>${t("modelCustomEndpointNoteTitle")}</strong><p>${t("modelCustomEndpointNote")}</p></div>` : ""}
    </section>` : accessNotice;
  const providerCards = providers.map((provider) => {
    const loaded = state.modelProviderModels?.[provider.id];
    const routeScopes = Object.entries(catalog.routes || {}).filter(([, route]) => route.provider_id === provider.id).map(([scope]) => scope);
    const models = (loaded?.models || []).slice(0, 10).map((item) => `<span class="model-token" title="${esc(item.id)}">${esc(item.id)}${item.context_length ? ` · ${Number(item.context_length).toLocaleString()} ctx` : ""}${Array.isArray(item.input_modalities) && item.input_modalities.length ? ` · ${esc(item.input_modalities.join("/"))}` : ""}</span>`).join("");
    const actions = canManage && provider.id !== "mock"
      ? `<div class="provider-actions">${provider.can_configure ? `<button type="button" class="btn btn-secondary btn-small" data-action="choose-provider-credential" data-provider="${esc(provider.id)}">${provider.configured ? t("modelCredentialEdit") : t("modelCredentialConfigure")}</button>` : ""}${provider.configured ? `${provider.supports_model_listing ? `<button type="button" class="btn btn-secondary btn-small" data-action="model-provider-discover" data-provider="${esc(provider.id)}">${t("modelDiscover")}</button><button type="button" class="btn btn-secondary btn-small" data-action="model-provider-probe" data-provider="${esc(provider.id)}">${t("modelTest")}</button>` : `<span class="form-hint">${t("modelManualIdOnly")}</span>`}` : ""}</div>`
      : "";
    return `<article class="model-provider-item ${provider.configured ? "is-configured" : ""}">
      <div class="model-provider-head"><div><h3>${esc(provider.name)}</h3><span class="model-provider-protocol">${esc(provider.protocol)}</span></div><span class="provider-state ${provider.configured ? "configured" : "not-configured"}">${provider.configured ? t("modelConfigured") : t("modelNotConfigured")}</span></div>
      <p>${esc(provider.description)}</p>
      <div class="model-provider-meta"><span>${t("modelActiveRoutes")}: <strong>${routeScopes.length}</strong></span><span>${provider.id === "mock" || provider.id === "ollama" ? t("modelNoKeyRequired") : provider.api_key_present ? t("modelServerKeyPresent") : t("modelServerKeyMissing")}</span><span>${esc(credentialSourceLabel(provider))}</span></div>
      ${provider.base_url ? `<div class="model-provider-url" title="${esc(provider.base_url)}">${esc(provider.base_url)}</div>` : ""}
      ${actions}
      ${loaded ? `<div class="model-discovered-list"><div class="meta-line"><span>${t("modelDiscovered")}</span><strong>${loaded.models_listed || loaded.models?.length || 0}</strong></div>${models || `<span class="form-hint">${t("modelNoModelsListed")}</span>`}</div>` : ""}
      </article>`;
  }).join("");
  const configuredProviders = providers.filter((item) => item.configured || item.id === (catalog.routes?.default?.provider_id));
  const activationCandidates = providers.filter((item) => item.id !== "mock" && item.configured);
  const activationDraftProvider = activationCandidates.find((item) => item.id === state.modelActivationDraft?.provider_id);
  const activationPreferred = activationDraftProvider
    || activationCandidates.find((item) => item.id === "openrouter")
    || activationCandidates.find((item) => item.id === model.provider)
    || activationCandidates[0];
  const activationProviderId = activationPreferred?.id || "";
  const activationProvider = activationPreferred;
  const activationModelId = activationDraftProvider && state.modelActivationDraft?.model_id != null
    ? state.modelActivationDraft.model_id
    : (activationProvider && activationProvider.id === model.provider ? model.model : activationProvider?.default_model || "");
  const runtime = state.modelRuntimeSettings || {};
  const activationChatStatus = state.chatModelStatus || {};
  const activationChatVerified = Boolean(activationChatStatus.inference_activated);
  const activationChatBadge = activationChatVerified ? t("modelActivationActive")
    : activationChatStatus.provider && activationChatStatus.provider !== "mock" ? t("modelActivationConfiguredNotActive") : t("chatLocalProvider");
  const activationChatBadgeClass = activationChatVerified ? "configured" : "not-configured";
  const activationOptions = activationCandidates.map((item) => `<option value="${esc(item.id)}"${item.id === activationProviderId ? " selected" : ""}>${esc(item.name)}</option>`).join("");
  const activationResult = state.modelActivationResult
    ? `<div class="model-activation-result ${state.modelActivationResult.success ? "is-success" : "is-error"}"><strong>${state.modelActivationResult.success ? t("modelActivationSucceeded") : t("modelActivationFailed")}</strong>${state.modelActivationResult.error ? `<p>${esc(state.modelActivationResult.error)}</p>` : `<p>${esc(state.modelActivationResult.test?.provider_name || state.modelActivationResult.test?.provider_id || "")} · ${esc(state.modelActivationResult.test?.model_id || "")} · ${Number(state.modelActivationResult.test?.latency_ms || 0)} ms</p><pre>${esc(state.modelActivationResult.test?.text || "")}</pre><small>${t("modelActivationSyntheticOnly")}</small><button type="button" class="btn btn-secondary btn-small" data-action="navigate-agent-chat">${t("modelActivationOpenChat")}</button>`}</div>` : "";
  const activationPanel = canManage ? `<section class="panel model-activation-panel"><div class="panel-head"><div><h2 class="panel-title">${t("modelActivationTitle")}</h2><p class="panel-subtitle">${t("modelActivationSubtitle")}</p></div><span class="provider-state ${activationChatBadgeClass}">${activationChatBadge}</span></div>
      <div class="model-activation-explanation"><p>${t("modelActivationMetadataDifference")}</p><p>${t("modelActivationSafety")}</p><p>${t("modelActivationRoleOverrides")}</p></div>
      ${activationCandidates.length ? `<div class="model-activation-form"><label>${t("modelActivationProvider")}<select class="form-control" id="modelActivationProvider">${activationOptions}</select></label><label>${t("modelActivationModel")}<input class="form-control" id="modelActivationModel" value="${esc(activationModelId)}" maxlength="200" placeholder="${esc(t("modelIdPlaceholder"))}" autocomplete="off"></label><label class="model-activation-team-option"><input id="modelEnableAgentTeam" type="checkbox"${runtime.effective_agent_models_enabled ? " checked" : ""}><span><strong>${t("modelActivationEnableTeam")}</strong><small>${t("modelActivationEnableTeamHelp")}</small></span></label><div class="model-activation-actions"><button type="button" class="btn btn-moss" data-action="activate-model-provider"${state.modelActivationLoading ? " disabled" : ""}>${state.modelActivationLoading ? t("modelActivationWorking") : t("modelActivationButton")}</button></div></div>` : `<div class="boundary-note"><strong>${t("modelActivationNeedConfiguredProvider")}</strong><p>${t("modelCredentialManagerSubtitle")}</p></div>`}
      ${activationResult}</section>` : "";
  const scopes = [
    ["default", "modelRouteDefault", "default"],
    ["chat", "modelRouteChat", "chat"],
    ["agents", "modelRouteAgents", "agents"],
    ["transcription", "modelRouteTranscription", "transcription"],
  ];
  const routeCards = scopes.map(([scope, labelKey]) => {
    const route = catalog.routes?.[scope] || { provider_id: "mock", model_id: "farmweave-deterministic-mock" };
    const draft = state.modelRouteDrafts?.[scope] || { provider_id: route.provider_id, model_id: route.model_id };
    const selectedProvider = draft.provider_id || route.provider_id;
    const provider = providers.find((item) => item.id === selectedProvider);
    const options = configuredProviders.map((item) => `<option value="${esc(item.id)}" ${selectedProvider === item.id ? "selected" : ""}>${esc(item.name)}</option>`).join("");
    const discovered = state.modelProviderModels?.[selectedProvider]?.models || [];
    const suggestions = discovered.map((item) => `<option value="${esc(item.id)}">${esc(item.name || item.id)}</option>`).join("");
    const generationTest = state.modelGenerationTests?.[scope];
    const generationResult = generationTest ? `<div class="model-generation-result ${generationTest.error ? "is-error" : ""}"><strong>${generationTest.loading ? t("modelGenerationTesting") : generationTest.error ? t("modelGenerationTestFailed") : t("modelGenerationTestSucceeded")}</strong>${generationTest.error ? `<p>${esc(generationTest.error)}</p>` : generationTest.loading ? `<p>${t("modelGenerationTestingHint")}</p>` : `<p>${esc(generationTest.provider_name || generationTest.provider_id)} · ${esc(generationTest.model_id)} · ${Number(generationTest.latency_ms || 0)} ms</p><pre>${esc(generationTest.text || "")}</pre><small>${t("modelGenerationBillingNote")}</small>`}</div>` : "";
    const controls = canManage ? `<div class="model-route-controls">
        <label>${t("modelProviderLabel")}<select class="form-control" data-route-provider="${scope}">${options}</select></label>
        <label>${t("modelIdLabel")}<input class="form-control" data-route-model="${scope}" list="model-list-${scope}" value="${esc(draft.model_id ?? route.model_id ?? "")}" placeholder="${t("modelIdPlaceholder")}" autocomplete="off"><datalist id="model-list-${scope}">${suggestions}</datalist></label>
        <div class="model-route-actions"><button type="button" class="btn btn-secondary btn-small" data-action="model-provider-discover" data-provider="${esc(selectedProvider)}">${t("modelDiscover")}</button><button type="button" class="btn btn-secondary btn-small" data-action="model-route-generation-test" data-scope="${scope}" ${generationTest?.loading ? "disabled" : ""}>${generationTest?.loading ? t("modelGenerationTesting") : t("modelTestGeneration")}</button><button type="button" class="btn btn-moss btn-small" data-action="save-model-route" data-scope="${scope}">${t("modelSaveRoute")}</button></div>
        ${generationResult}
      </div>` : `<div class="model-route-readonly"><strong>${esc(provider?.name || selectedProvider)}</strong><code>${esc(route.model_id || "—")}</code></div>`;
    return `<article class="model-route-card"><div class="model-route-head"><div><h3>${t(labelKey)}</h3><p>${t(`modelRouteHelp_${scope}`)}</p></div><span class="provider-state configured">${esc(route.provider_id || "mock")}</span></div>${controls}</article>`;
  }).join("");
  const agentRouteRows = (state.modelAgentRoutes || []).map((route) => {
    const draft = state.modelAgentRouteDrafts?.[route.role_key] || { provider_id: route.provider_id, model_id: route.model_id };
    const selectedProvider = draft.provider_id || route.provider_id;
    const provider = providers.find((item) => item.id === selectedProvider);
    const options = configuredProviders.map((item) => `<option value="${esc(item.id)}" ${selectedProvider === item.id ? "selected" : ""}>${esc(item.name)}</option>`).join("");
    const discovered = state.modelProviderModels?.[selectedProvider]?.models || [];
    const suggestions = discovered.map((item) => `<option value="${esc(item.id)}">${esc(item.name || item.id)}</option>`).join("");
    const inherited = route.inherited_from_agents_route;
    const controls = canManage ? `<div class="model-agent-route-controls">
      <label>${t("modelProviderLabel")}<select class="form-control" data-agent-route-provider="${esc(route.role_key)}">${options}</select></label>
      <label>${t("modelIdLabel")}<input class="form-control" data-agent-route-model="${esc(route.role_key)}" list="agent-model-list-${esc(route.role_key)}" value="${esc(draft.model_id || "")}" placeholder="${t("modelIdPlaceholder")}" autocomplete="off"><datalist id="agent-model-list-${esc(route.role_key)}">${suggestions}</datalist></label>
      <div class="model-agent-route-actions"><button type="button" class="btn btn-moss btn-small" data-action="save-agent-model-route" data-role="${esc(route.role_key)}">${t("modelAgentRouteSave")}</button>${!inherited ? `<button type="button" class="btn btn-quiet btn-small" data-action="reset-agent-model-route" data-role="${esc(route.role_key)}">${t("modelAgentRouteInherit")}</button>` : ""}</div>
    </div>` : `<div class="model-route-readonly"><strong>${esc(provider?.name || selectedProvider)}</strong><code>${esc(route.model_id || "—")}</code></div>`;
    return `<article class="model-agent-route-card"><div class="model-agent-route-head"><div><h3>${esc(route.role_name)}</h3><small><code>${esc(route.role_key)}</code></small></div><span class="provider-state ${route.configured ? "configured" : "not-configured"}">${inherited ? t("modelAgentRouteInherited") : t("modelAgentRouteOverride")}</span></div>${controls}<p class="form-hint">${inherited ? t("modelAgentRouteFallbackHint") : t("modelAgentRouteOverrideHint")}</p></article>`;
  }).join("");
  const agentRouteSection = `<section class="panel model-agent-routes-panel"><div class="panel-head"><div><h2 class="panel-title">${t("modelAgentRoutingTitle")}</h2><p class="panel-subtitle">${t("modelAgentRoutingSubtitle")}</p></div><span class="model-catalog-count">${(state.modelAgentRoutes || []).length} ${t("agentsCountLabel")}</span></div><div class="model-agent-route-grid">${agentRouteRows || empty(t("modelAgentRoutesUnavailable"))}</div><p class="form-hint">${t("modelAgentRoutingBoundary")}</p></section>`;
  const groupedRows = (usage.by_provider || []).map((row) => `<tr><td><strong>${esc(row.provider_id)}</strong><span class="table-secondary">${esc(row.model_id)}</span></td><td>${Number(row.requests || 0).toLocaleString()}</td><td>${Number(row.failed || 0).toLocaleString()}</td><td>${Number(row.total_tokens || 0).toLocaleString()}</td><td>${row.known_cost_usd == null ? "—" : `$${Number(row.known_cost_usd).toFixed(6)}`}</td><td>${row.avg_latency_ms == null ? "—" : `${Math.round(Number(row.avg_latency_ms))} ms`}</td></tr>`).join("");
  const recentRows = (usage.recent || []).slice(0, 8).map((row) => `<tr><td>${dateTime(row.created_at)}</td><td>${esc(row.scope)} · ${esc(row.operation)}</td><td>${esc(row.provider_id)}<span class="table-secondary">${esc(row.model_id)}</span></td><td>${badge(row.status)}</td><td>${row.total_tokens == null ? "—" : Number(row.total_tokens).toLocaleString()}</td><td>${row.latency_ms == null ? "—" : `${row.latency_ms} ms`}</td></tr>`).join("");
  const probe = state.modelProbe ? `<div class="model-probe-result"><strong>${esc(state.modelProbe.status || "UNKNOWN")}</strong><span>${esc(state.modelProbe.provider || "")} · ${esc(state.modelProbe.note || "")}</span></div>` : "";
  return `${pageHeading(t("navModels"), t("modelTitle"), t("modelSubtitle"), canManage ? button("model-refresh-usage", t("modelRefreshUsage"), "btn-secondary") : "")}
    <section class="model-gateway-overview">
      <div class="model-gateway-primary"><span class="model-eyebrow">${t("modelActiveRoute")}</span><h2>${esc(model.display_name || t("mockProvider"))}</h2><div class="model-active-id">${esc(model.provider || "mock")} · ${esc(model.model || "farmweave-deterministic-mock")}</div><p>${t("modelGatewayIntro")}</p></div>
      <div class="model-gateway-stats"><div><strong>${configuredCount}</strong><span>${t("modelConfiguredProviders")}</span></div><div><strong>${Number(totals.requests || 0).toLocaleString()}</strong><span>${t("modelTotalRequests")}</span></div><div><strong>${Number(totals.total_tokens || 0).toLocaleString()}</strong><span>${t("modelTotalTokens")}</span></div><div><strong>${totals.avg_latency_ms == null ? "—" : `${Math.round(Number(totals.avg_latency_ms))} ms`}</strong><span>${t("modelAverageLatency")}</span></div></div>
    </section>
    ${probe}
    ${credentialManager}
    ${activationPanel}
    <div class="model-section-heading"><div><h2>${t("modelRoutingTitle")}</h2><p>${t("modelRoutingSubtitle")}</p></div></div>
    ${canManage ? `<div class="model-route-grid">${routeCards}</div>` : `<div class="boundary-note"><strong>${t("modelSupervisorRequired")}</strong><p>${t("modelRouteReadOnly")}</p></div>`}
    ${agentRouteSection}
    <div class="model-section-heading"><div><h2>${t("modelProviderCatalogTitle")}</h2><p>${t("modelProviderCatalogSubtitle")}</p></div><span class="model-catalog-count">${providers.length} ${t("modelProvidersLabel")}</span></div>
    <div class="model-provider-grid">${providerCards || empty(t("modelNoProviders"))}</div>
    <section class="panel model-usage-panel"><div class="panel-head"><div><h2 class="panel-title">${t("modelUsageTitle")}</h2><p class="panel-subtitle">${t("modelUsageSubtitle")}</p></div>${canManage ? button("model-refresh-usage", t("refresh"), "btn-secondary btn-small") : ""}</div>
      <div class="model-usage-kpis"><div><strong>${Number(totals.succeeded || 0).toLocaleString()}</strong><span>${t("modelSuccessfulCalls")}</span></div><div><strong>${Number(totals.failed || 0).toLocaleString()}</strong><span>${t("modelFailedCalls")}</span></div><div><strong>${totals.known_cost_usd == null ? "—" : `$${Number(totals.known_cost_usd).toFixed(6)}`}</strong><span>${t("modelKnownCost")}</span></div></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>${t("modelProviderAndModel")}</th><th>${t("modelRequests")}</th><th>${t("modelFailures")}</th><th>${t("modelTokens")}</th><th>${t("modelKnownCost")}</th><th>${t("modelLatency")}</th></tr></thead><tbody>${groupedRows || `<tr><td colspan="6">${t("modelNoUsage")}</td></tr>`}</tbody></table></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>${t("timestamp")}</th><th>${t("modelOperation")}</th><th>${t("modelProviderAndModel")}</th><th>${t("status")}</th><th>${t("modelTokens")}</th><th>${t("modelLatency")}</th></tr></thead><tbody>${recentRows || `<tr><td colspan="6">${t("modelNoUsage")}</td></tr>`}</tbody></table></div>
      <p class="form-hint">${t("modelCostBoundary")}</p>
    </section>
    <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("modelSummary")}</h2><p class="panel-subtitle">${t("summaryBoundary")}</p></div>${latest && canManage ? button("model-advice", t("generateSummary"), "btn-moss", latest.id) : ""}</div><div class="panel-body">${output}</div></section>
    <div class="boundary-note"><strong>${t("modelSecretBoundary")}</strong><p>${t("modelSecretBoundaryText")}</p></div>`;
}

function activityPage(state) {
  const rows = (state.audit || []).map((item) => `<tr><td>${dateTime(item.created_at)}</td><td><span class="table-primary">${esc(item.action)}</span><span class="table-secondary">${esc(item.actor_id)}</span></td><td>${esc(item.entity_type)}<span class="table-secondary">${esc(item.entity_id)}</span></td><td><code>${esc(JSON.stringify(item.details || {}))}</code></td></tr>`).join("");
  return `${pageHeading(t("navActivity"), t("activityTitle"), t("activitySubtitle"), button("refresh", t("refresh"), "btn-secondary"))}
    <section class="panel"><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("timestamp")}</th><th>${t("event")}</th><th>${t("entity")}</th><th>${t("details")}</th></tr></thead><tbody>${rows || `<tr><td colspan="4">${empty(t("noAudit"))}</td></tr>`}</tbody></table></div></section>`;
}

function settingsPage(state) {
  const settings = state.settings || {};
  const model = settings.model_gateway || {};
  const robots = settings.robot_adapters || [];
  const sensors = settings.sensor_adapters || [];
  return `${pageHeading(t("navSettings"), t("settingsTitle"), t("settingsSubtitle"), button("open-model-gateway", t("openModelGateway"), "btn-moss"))}
    <div class="settings-grid">
      <section class="setting-card"><h3>${t("runtime")}</h3>
        ${settingRow(t("environment"), settings.environment || "LOCAL_DEMO")}
        ${settingRow(t("database"), settings.database || "SQLite")}
        ${settingRow(t("dataMode"), settings.data_mode || "SIMULATED")}
        ${settingRow(t("appVersion"), settings.version || "0.1.0")}
      </section>
      <section class="setting-card"><h3>${t("integrationStatus")}</h3>
        ${settingRow(t("robotConnect"), robots[0]?.state || "—")}
        ${settingRow(t("sensorConnect"), sensors[0]?.state || "—")}
        ${settingRow(t("sensorAdapterContract"), sensors[0]?.conformance ? `${sensors[0].conformance.status} (${sensors[0].conformance.checks_passed}/${sensors[0].conformance.checks_total})` : "—")}
        ${settingRow(t("sensorQuantities"), (sensors[0]?.supported_quantities || []).join(", ") || "—")}
        ${settingRow(t("restJsonIngress"), sensors[1]?.state || "—")}
        ${settingRow(t("agentGateway"), "NATIVE + ADAPTER SLOT")}
        ${settingRow(t("modelGateway"), model.display_name || "Mock Provider")}
      </section>
      <section class="setting-card"><h3>${t("language")}</h3><div class="setting-row"><span>${t("language")}</span><strong>${esc(getLanguage())}</strong></div><div class="setting-row"><span>${t("providerServerSide")}</span><strong>SERVER SIDE</strong></div></section>
      <section class="setting-card"><h3>${t("modelGateway")}</h3>${settingRow(t("activeProvider"), model.display_name || "Mock Provider")}${settingRow(t("modelName"), model.model || "—")}${settingRow(t("configuration"), model.configured ? t("providerAvailable") : t("providerNotConfigured"))}</section>
    </div>
    <section class="panel model-credentials-shortcut"><div><h2 class="panel-title">${t("modelCredentialShortcutTitle")}</h2><p class="panel-subtitle">${t("modelCredentialShortcutText")}</p>${state.user?.role === "DEMO" ? `<p class="form-hint">${t("modelDemoLockedText")}</p>` : `<p class="form-hint">${t("modelCredentialSettingsHint")}</p>`}</div>${button("open-model-gateway", t("openModelGateway"), "btn-moss")}</section>
    ${state.user?.role === "DEMO" ? `<div class="boundary-note"><strong>${t("demoGuestRole")}</strong><p>${t("demoNoAccount")}</p></div>` : `<section class="panel auth-self-panel"><div class="panel-head"><div><h2 class="panel-title">${t("authMyAccount")}</h2><p class="panel-subtitle">${esc(state.user?.display_name || state.user?.username || "")}</p></div>${button("change-own-password", t("authChangePassword"), "btn-secondary")}</div><p class="form-hint">${t("authSelfPasswordNote")}</p></section>`}
    ${state.user?.role === "SUPERVISOR" ? `<section class="panel auth-team-panel"><div class="panel-head"><div><h2 class="panel-title">${t("authUsersTitle")}</h2><p class="panel-subtitle">${t("authUsersIntro")}</p></div>${button("create-user", t("authCreateOperator"), "btn-moss")}</div><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("authUsername")}</th><th>${t("authRole")}</th><th>${t("status")}</th><th></th></tr></thead><tbody>${(state.users || []).map((user) => `<tr><td><span class="table-primary">${esc(user.display_name || user.username)}</span><span class="table-secondary">${esc(user.username)}</span></td><td>${t(user.role === "SUPERVISOR" ? "authRoleSupervisor" : "authRoleOperator")}</td><td>${user.is_active ? t("authActive") : t("authInactive")}</td><td>${user.id !== state.user.id ? `${button("reset-user-password", t("authResetPassword"), "btn-secondary btn-small", user.id)} ${user.is_active ? button("deactivate-user", t("authDeactivate"), "btn-danger btn-small", user.id) : ""}` : "—"}</td></tr>`).join("") || `<tr><td colspan="4">${t("noActivity")}</td></tr>`}</tbody></table></div></section>` : ""}
    <div class="warning-card"><strong>${t("localOnlyTitle")}</strong><p>${t("localOnlyText")}</p></div>`;
}

function safetyPage(state) {
  const safety = state.safetyStatus || {};
  const inhibited = Boolean(safety.dispatch_inhibited);
  const action = inhibited
    ? `<span data-supervisor-only>${button("release-dispatch-inhibit", t("releaseDispatchInhibit"), "btn-secondary")}</span>`
    : button("enable-dispatch-inhibit", t("enableDispatchInhibit"), "btn-danger");
  return `${pageHeading(t("navSafety"), t("safetyTitle"), t("safetySubtitle"), action)}
    <div class="${inhibited ? "warning-card" : "boundary-note"}">
      <strong>${inhibited ? t("dispatchInhibited") : t("dispatchEnabled")}</strong>
      <p>${esc(safety.reason || t("noSafetyChangeReason"))}</p>
      <p>${esc(safety.scope || "LOCAL_SOFTWARE_DISPATCH_ONLY")} · ${dateTime(safety.updated_at)}</p>
    </div>
    <div class="content-grid equal">
      <section class="panel"><div class="panel-head"><h2 class="panel-title">${t("softwareInhibitTitle")}</h2>${badge(inhibited ? "BLOCKED" : "READY")}</div>
        <div class="panel-body"><p>${t("softwareInhibitDescription")}</p>
          ${settingRow(t("changedBy"), safety.changed_by || "—")}
          ${settingRow(t("dispatchReservations"), inhibited ? t("blocked") : t("allowed"))}
          ${settingRow(t("physicalEstopAvailable"), safety.physical_estop_available ? t("yes") : t("no"))}
        </div>
      </section>
      <section class="panel"><div class="panel-head"><h2 class="panel-title">${t("physicalSafetyBoundary")}</h2></div>
        <div class="panel-body"><div class="warning-card"><strong>${t("physicalEstopSeparate")}</strong><p>${t("physicalSafetyBoundaryText")}</p></div>
          <p class="page-subtitle">${t("softwareInhibitAuditNote")}</p>
        </div>
      </section>
    </div>`;
}

function evidenceLedgerPage(state) {
  const ledger = state.evidenceLedger || { sources: [], claims: [], conflicts: [] };
  const sources = ledger.sources || [];
  const claims = ledger.claims || [];
  const conflicts = ledger.conflicts || [];
  const supervisor = state.user?.role === "SUPERVISOR";
  const demo = state.user?.role === "DEMO";
  const sourceTypes = ["OPERATOR_NOTE", "OBSERVATION", "ASSET_RECORD", "MISSION_RECORD", "EXECUTION_LOG", "AGENT_OUTPUT", "NEXUS_OUTPUT", "EXTERNAL_DOCUMENT", "OTHER"];
  const evidenceClasses = demo ? ["USER_PROVIDED", "SIMULATED", "AI_GENERATED"] : ["USER_PROVIDED", "SIMULATED", "EXTERNAL_REPORTED", "PHYSICAL_REPORTED", "AI_GENERATED", "DOCUMENTARY"];
  const sourceCards = sources.map((source) => `<article class="boundary-note">
    <div class="card-row"><strong>${esc(source.title)}</strong>${badge(source.review_status)}</div>
    <p>${esc(source.source_type)} · ${esc(source.evidence_class)} · ${dateTime(source.created_at)}</p>
    ${source.reference ? `<p>${esc(source.reference)}</p>` : ""}
    <p class="form-hint">SHA-256: <code>${esc(source.sha256)}</code></p>
    ${source.review_reason ? `<p>${esc(source.review_reason)}</p>` : ""}
    ${supervisor && source.review_status === "UNREVIEWED" ? `<div class="button-row">${button("review-evidence-source", t("markSourceReviewed"), "btn-secondary btn-small", source.id, `data-review-status="HUMAN_REVIEWED"`)}${button("review-evidence-source", t("rejectSource"), "btn-secondary btn-small", source.id, `data-review-status="REJECTED"`)}</div>` : ""}
  </article>`).join("");
  const claimCards = claims.map((claim) => {
    const reviewLabel = claim.review_status === "REVIEWED_SUPPORTED" ? t("reviewedSupported") : claim.review_status === "REVIEWED_UNSUPPORTED" ? t("reviewedUnsupported") : t("unreviewed");
    return `<article class="boundary-note">
      <div class="card-row"><strong>${esc(claim.subject)} · ${esc(claim.predicate)}</strong>${badge(claim.review_status)}</div>
      <p><strong>${esc(claim.value_text)} ${esc(claim.unit || "")}</strong> · ${esc(claim.context || "—")}</p>
      <p>${t("evidenceSources")}: ${(claim.sources || []).map((item) => esc(item.title)).join(" · ") || "—"}</p>
      ${claim.review_reason ? `<p>${esc(claim.review_reason)}</p>` : `<p class="form-hint">${esc(reviewLabel)}</p>`}
      ${supervisor && claim.review_status === "UNREVIEWED" ? `<div class="button-row">${button("review-claim", t("supportClaim"), "btn-secondary btn-small", claim.id, `data-review-status="REVIEWED_SUPPORTED"`)}${button("review-claim", t("rejectClaim"), "btn-secondary btn-small", claim.id, `data-review-status="REVIEWED_UNSUPPORTED"`)}</div>` : ""}
    </article>`;
  }).join("");
  const conflictCards = conflicts.map((conflict) => {
    const stateLabel = conflict.status === "WORKING_A" ? t("conflictWorkingA") : conflict.status === "WORKING_B" ? t("conflictWorkingB") : conflict.status === "INCOMPARABLE" ? t("conflictIncomparable") : t("conflictOpen");
    return `<article class="boundary-note">
      <div class="card-row"><strong>${esc(conflict.subject)} · ${esc(conflict.predicate)}</strong>${badge(conflict.status)}</div>
      <p>A: <strong>${esc(conflict.value_a)} ${esc(conflict.unit_a || "")}</strong> · B: <strong>${esc(conflict.value_b)} ${esc(conflict.unit_b || "")}</strong></p>
      <p>${esc(conflict.conflict_type)} · ${esc(stateLabel)}</p>
      ${conflict.rationale ? `<p>${esc(conflict.rationale)}</p>` : ""}
      ${supervisor && conflict.status === "OPEN" ? button("resolve-claim-conflict", t("resolveConflict"), "btn-secondary btn-small", conflict.id) : ""}
    </article>`;
  }).join("");
  const sourceOptions = sources.map((source) => `<option value="${esc(source.id)}">${esc(source.title)} · ${esc(source.evidence_class)}</option>`).join("");
  return `${pageHeading(t("evidenceTitle"), t("evidenceTitle"), t("evidenceSubtitle"), button("refresh", t("refresh"), "btn-secondary"))}
    <div class="warning-card"><strong>${t("evidenceBoundary")}</strong><p>${t("sourceReviewNote")}</p><p>${t("claimReviewNote")}</p></div>
    <div class="content-grid equal">
      <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("evidenceSources")} · ${sources.length}</h2><p class="panel-subtitle">${t("sourceTypeNote")}</p></div></div>
        <div class="panel-body">
          <form id="evidenceSourceForm" class="stack-form" data-ledger-form="source">
            <div class="form-field"><label for="ledgerSourceTitle">${t("sourceTitle")}</label><input id="ledgerSourceTitle" maxlength="160" required></div>
            <div class="form-row"><div class="form-field"><label for="ledgerSourceType">${t("sourceType")}</label><select id="ledgerSourceType">${sourceTypes.map((value) => `<option>${value}</option>`).join("")}</select></div>
              <div class="form-field"><label for="ledgerEvidenceClass">${t("evidenceClass")}</label><select id="ledgerEvidenceClass">${evidenceClasses.map((value) => `<option>${value}</option>`).join("")}</select></div></div>
            <div class="form-field"><label for="ledgerSourceReference">${t("sourceReference")}</label><input id="ledgerSourceReference" maxlength="1024" placeholder="https://… or local record ID"></div>
            <div class="form-field"><label for="ledgerSourceSnapshot">${t("sourceSnapshot")}</label><textarea id="ledgerSourceSnapshot" rows="3" maxlength="12000"></textarea></div>
            <button class="btn btn-primary" type="submit">${t("saveSource")}</button>
          </form>
          <div class="stack-list">${sourceCards || empty(t("noEvidenceSources"))}</div>
        </div>
      </section>
      <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("evidenceClaims")} · ${claims.length}</h2><p class="panel-subtitle">${t("claimReviewNote")}</p></div></div>
        <div class="panel-body">
          <form id="evidenceClaimForm" class="stack-form" data-ledger-form="claim">
            <div class="form-field"><label for="ledgerClaimSubject">${t("claimSubject")}</label><input id="ledgerClaimSubject" maxlength="180" required></div>
            <div class="form-field"><label for="ledgerClaimPredicate">${t("claimPredicate")}</label><input id="ledgerClaimPredicate" maxlength="120" required></div>
            <div class="form-row"><div class="form-field"><label for="ledgerClaimValue">${t("claimValue")}</label><input id="ledgerClaimValue" maxlength="300" required></div><div class="form-field"><label for="ledgerClaimUnit">${t("claimUnit")}</label><input id="ledgerClaimUnit" maxlength="48"></div></div>
            <div class="form-field"><label for="ledgerClaimContext">${t("claimContext")}</label><input id="ledgerClaimContext" maxlength="240"></div>
            <div class="form-field"><label for="ledgerClaimSources">${t("claimSources")}</label><select id="ledgerClaimSources" multiple required size="4">${sourceOptions}</select><span class="form-hint">${t("selectSource")}</span></div>
            <button class="btn btn-primary" type="submit" ${sources.length ? "" : "disabled"}>${t("saveClaim")}</button>
          </form>
          <div class="stack-list">${claimCards || empty(t("noClaims"))}</div>
        </div>
      </section>
    </div>
    <section class="panel"><div class="panel-head"><div><h2 class="panel-title">${t("evidenceConflicts")} · ${conflicts.length}</h2><p class="panel-subtitle">${t("conflictNote")}</p></div></div><div class="panel-body stack-list">${conflictCards || empty(t("noConflicts"))}</div></section>`;
}

function settingRow(label, value) {
  return `<div class="setting-row"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
}

export function renderPage(page, state) {
  const renderers = {
    overview: overviewPage,
    assets: assetsPage,
    "robot-connect": robotConnectPage,
    capabilities: capabilitiesPage,
    missions: missionsPage,
    observations: observationsPage,
    evidence: evidenceLedgerPage,
    agents: agentsPage,
    models: modelsPage,
    activity: activityPage,
    settings: settingsPage,
    safety: safetyPage,
  };
  return (renderers[page] || overviewPage)(state);
}

export function missionDialog(mission) {
  const tasks = (mission.tasks || []).map((task) => `<tr><td>${esc(task.task_type)}</td><td>${esc(task.skill)}</td><td>${badge(task.status)}</td><td>${esc(task.assigned_asset_id || "—")}</td></tr>`).join("");
  const timeline = (mission.events || []).map((event) => `<div class="timeline-item"><span class="timeline-marker"></span><div class="timeline-copy"><strong>${esc(event.event_type)}${event.to_state ? ` · ${esc(statusLabel(event.to_state))}` : ""}</strong><span>${esc(event.actor_id)}${event.payload && Object.keys(event.payload).length ? ` · ${esc(JSON.stringify(event.payload))}` : ""}</span></div><time class="timeline-time">${dateTime(event.occurred_at)}</time></div>`).join("");
  const commands = (mission.commands || []).map((command) => {
    const eventSequence = (command.execution_events || []).map((event, index) =>
      `#${event.sequence_no ?? index + 1} ${event.state}`
    ).join(" → ") || t("awaitingExecutionEvents");
    const advance = command.simulator_step_available
      ? button("advance-simulator", t("advanceSimulatorStep"), "btn-secondary btn-small", command.id, `data-mission-id="${esc(mission.id)}" data-sequence-no="${esc(command.next_event_sequence || 1)}"`)
      : "";
    return `<div class="boundary-note"><strong>${t("commandStatus")}: ${esc(command.status)}</strong><p>${t("acknowledgement")}: ${esc(command.acknowledgements?.[0]?.state || "—")} · ${t("execution")}: ${esc(eventSequence)}</p>${command.simulator_step_available ? `<p>${t("asyncSimulatorNote")}</p>${advance}` : ""}</div>`;
  }).join("");
  const evidence = (mission.evidence || []).map((entry) => {
    const trustLabel = entry.verification_status === "OPERATOR_REPORTED_UNVERIFIED" ? t("operatorReportedUnverified") : entry.evidence_class === "SIMULATED" ? t("simulatorConfirmed") : t("externalReported");
    return `<div class="boundary-note"><strong>${esc(entry.evidence_type)} · ${esc(entry.verification_status)}</strong><p>${trustLabel}</p>${entry.source_id ? `<p>${t("source")}: ${esc(entry.source_id)}</p>` : ""}</div>`;
  }).join("") || `<div class="empty-state">${t("noEvidence")}</div>`;
  const decisions = (mission.decisions || []).map((decision) => `<div class="timeline-item"><span class="timeline-marker"></span><div class="timeline-copy"><strong>${esc(decision.decision)}</strong><span>${esc(decision.actor_id)} · ${esc(decision.reason)}</span></div><time class="timeline-time">${dateTime(decision.created_at)}</time></div>`).join("") || `<div class="table-secondary">${t("approvalRequired")}</div>`;
  const uncertainty = mission.status === "UNKNOWN" ? `<div class="warning-card"><strong>${t("unknownReason")}</strong><p>${t("unknownNoRetry")}</p></div>` : "";
  const latestPreflight = mission.preflight_runs?.[0]?.result;
  const preflightSection = latestPreflight ? `<section class="panel mission-dialog-section"><div class="panel-head"><h3 class="panel-title">${t("preflightTitle")}</h3></div><div class="panel-body">${preflightDialog(latestPreflight)}</div></section>` : "";
  return `<div class="mission-dialog-summary"><div class="meta-line"><span>${t("status")}</span>${badge(mission.status)}</div><div class="meta-line"><span>${t("assignedAsset")}</span><strong>${esc(mission.asset?.name || "—")}</strong></div><div class="meta-line"><span>${t("sourceObservation")}</span><strong>${esc(mission.source_observation_id)}</strong></div><p class="page-subtitle">${esc(mission.summary)}</p></div>${uncertainty}${preflightSection}
    <div class="panel mission-dialog-section"><div class="panel-head"><h3 class="panel-title">${t("taskBreakdown")}</h3></div><div class="table-wrap"><table class="data-table"><thead><tr><th>${t("taskInspection")}</th><th>${t("capabilities")}</th><th>${t("status")}</th><th>${t("assignedAsset")}</th></tr></thead><tbody>${tasks}</tbody></table></div></div>
    <div class="content-grid equal mission-dialog-grid"><section class="panel"><div class="panel-head"><h3 class="panel-title">${t("decisions")}</h3></div><div class="panel-body"><div class="timeline">${decisions}</div></div></section><section class="panel"><div class="panel-head"><h3 class="panel-title">${t("executionEvidence")}</h3></div><div class="panel-body">${commands}${evidence}</div></section></div>
    <section class="panel mission-dialog-section"><div class="panel-head"><h3 class="panel-title">${t("missionTimeline")}</h3></div><div class="panel-body"><div class="timeline">${timeline || empty(t("noActivity"))}</div></div></section>`;
}

const preflightCheckTranslations = {
  mission_ready: "preflightMissionReady",
  human_approval: "preflightHumanApproval",
  dispatch_inhibit: "preflightDispatchInhibit",
  observation_evidence: "preflightObservationEvidence",
  observation_freshness: "preflightObservationFreshness",
  skill_catalog: "preflightSkillCatalog",
  skill_contract: "preflightSkillContract",
  asset_readiness: "preflightAssetReadiness",
  asset_capability: "preflightAssetCapability",
  runtime_adapter: "preflightRuntimeAdapter",
  adapter_asset_match: "preflightAdapterAssetMatch",
  adapter_skill: "preflightAdapterSkill",
  adapter_capability_contract: "preflightAdapterCapabilityContract",
  runtime_health: "preflightRuntimeHealth",
  execution_boundary: "preflightExecutionBoundary",
};

export function preflightDialog(result) {
  const passed = result?.can_dispatch === true;
  const checks = (result?.checks || []).map((check) => `
    <section class="robot-check-row preflight-check-row">
      <h4>${t(preflightCheckTranslations[check.key] || "preflightUnknownCheck")}</h4>
      <div class="robot-check-fields"><div class="meta-line"><span>${t("status")}</span>${badge(check.status === "PASS" ? t("checkPass") : t("checkFail"))}</div></div>
      ${check.detail ? `<p class="preflight-check-detail">${esc(check.detail)}</p>` : ""}
    </section>`).join("");
  return `<div class="boundary-note"><strong>${t("preflightReadOnly")}</strong><p>${t(passed ? "preflightAllPassed" : "preflightBlocked")}</p><p>${t("preflightScope")}: ${esc(result?.scope || "LOCAL_SIMULATOR_ONLY")}</p><p>${t("physicalControlDisabled")}</p></div>
    <div class="robot-assessment-list">${checks}</div>`;
}

export function reconciliationDialog() {
  return `<div class="warning-card"><strong>${t("reconciliationTrustNote")}</strong><p>${t("unknownNoRetry")}</p></div>
    <div class="form-field"><label for="reconciliationAction">${t("reconciliationAction")}</label><select id="reconciliationAction" required>
      <option value="NOT_EXECUTED_CONFIRMED">${t("reconciliationNotExecuted")}</option>
      <option value="EXECUTION_FAILED_CONFIRMED">${t("reconciliationFailed")}</option>
      <option value="KEEP_UNKNOWN">${t("reconciliationKeepUnknown")}</option>
    </select></div>
    <div class="form-field"><label for="reconciliationEvidenceRef">${t("reconciliationEvidenceRef")}</label><input id="reconciliationEvidenceRef" maxlength="500" placeholder="Ticket, operator log, inspection record…"><span class="form-hint">${t("reconciliationEvidenceHint")}</span></div>
    <div class="form-field"><label for="reconciliationReason">${t("reconciliationReason")}</label><textarea id="reconciliationReason" rows="4" maxlength="500" required></textarea></div>
    <div class="boundary-note"><strong>${t("operatorReportedUnverified")}</strong><p>${t("reconciliationNoComplete")}</p></div>`;
}

export function agentCandidateDialog() {
  return `<p class="page-subtitle">${t("agentCandidateIntro")}</p><div class="form-grid">
    <div class="form-field"><label for="agentCandidateName">${t("agentCandidateName")}</label><input id="agentCandidateName" maxlength="120" required></div>
    <div class="form-field"><label for="agentCandidateProvider">${t("provider")}</label><input id="agentCandidateProvider" maxlength="120" required></div>
    <div class="form-field"><label for="agentCandidateVersion">${t("version")}</label><input id="agentCandidateVersion" maxlength="40" required placeholder="1.0.0"></div>
    <div class="form-field"><label for="agentCandidateTransport">${t("agentTransport")}</label><select id="agentCandidateTransport"><option value="A2A">A2A</option><option value="REST_ADAPTER">REST adapter</option><option value="GRPC_ADAPTER">gRPC adapter</option><option value="SDK_ADAPTER">SDK adapter</option><option value="CUSTOM_ADAPTER">Custom adapter</option></select></div>
    <div class="form-field full"><label for="agentCandidateDocs">${t("documentationRef")}</label><input id="agentCandidateDocs" maxlength="500" type="url" placeholder="https://…"></div>
    <div class="form-field full"><label for="agentCandidateCapabilities">${t("declaredCapabilities")}</label><input id="agentCandidateCapabilities" maxlength="1000" required placeholder="field.analysis, crop.disease.screening"><span class="form-hint">${t("agentCapabilityHint")}</span></div>
    <div class="form-field full"><label for="agentCandidatePermissions">${t("requestedPermissions")}</label><input id="agentCandidatePermissions" maxlength="300" value="read:observations,propose:missions"><span class="form-hint">${t("agentPermissionHint")}</span></div>
    <div class="form-field full"><div class="warning-card"><strong>${t("agentCandidateMetadataOnlyTitle")}</strong><p>${t("agentCandidateMetadataOnly")}</p></div></div>
  </div>`;
}

export function registerAssetDialog() {
  return `<p class="page-subtitle">${t("addAssetIntro")}</p><div class="form-grid">
    <div class="form-field full"><label for="assetNameInput">${t("assetName")}</label><input id="assetNameInput" name="name" maxlength="120" required autocomplete="off"></div>
    <div class="form-field"><label for="assetTypeInput">${t("assetType")}</label><select id="assetTypeInput" name="asset_type"><option value="sensor">${t("typeSensor")}</option><option value="ground_robot">${t("typeGroundRobot")}</option><option value="uav">${t("typeUav")}</option><option value="tractor">${t("typeTractor")}</option><option value="robotic_arm">${t("typeArm")}</option><option value="fixed_automation">${t("typeFixed")}</option><option value="other">${t("typeOther")}</option></select></div>
    <div class="form-field"><label for="assetLocationInput">${t("assetLocation")}</label><input id="assetLocationInput" name="location" maxlength="120" placeholder="${t("locationPlaceholder")}"></div>
    <div class="form-field full"><span class="form-hint">${t("assetManualBadge")} — ${t("noHardware")}. ${t("assetBoundaryText")}</span></div>
  </div>`;
}
