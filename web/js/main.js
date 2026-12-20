import { api } from "./api.js";
import { applyTranslations, getLanguage, setLanguage, t } from "./i18n.js";
import { bindSidebarNavigation, updateSidebarNavigation } from "./navigation.js";
import {
  missionDialog, preflightDialog, reconciliationDialog, registerAssetDialog, agentCandidateDialog, renderPage, sensorIngressGuideDialog,
  robotAdapterDialog, robotIntegrationDialog, robotAssessmentDialog, robotReviewDialog,
} from "./views.js";

const state = {
  page: location.hash.replace(/^#\/?/, "") || "overview",
  overview: null,
  health: null,
  assets: [],
  robotConnect: null,
  capabilities: null,
  maintenanceRuns: { runs: [], summary: {} },
  observations: [],
  evidenceLedger: { sources: [], claims: [], conflicts: [] },
  missions: [],
  agents: [],
  agentOrchestration: {},
  selectedAgentRun: null,
  audit: [],
  settings: null,
  safetyStatus: null,
  modelStatus: null,
  chatModelStatus: null,
  modelRuntimeSettings: null,
  modelActivationDraft: null,
  modelActivationResult: null,
  modelActivationLoading: false,
  modelSummary: null,
  modelProbe: null,
  modelGenerationTests: {},
  modelProviderCatalog: null,
  modelProviderModels: {},
  modelUsage: null,
  modelRouteDrafts: {},
  modelAgentRoutes: [],
  modelAgentRouteDrafts: {},
  modelCredentialProvider: "openai",
  modelManagementLoading: false,
  agentTestResult: null,
  agentChatProfiles: [],
  agentChatConversations: [],
  agentChatMemory: [],
  agentChatCurrent: null,
  agentChatDraftAttachments: [],
  agentChatDraft: "",
  agentChatBusy: false,
  agentChatTeamBusy: false,
  agentChatRecording: false,
  agentChatLoading: false,
  chatRecorder: null,
  chatRecorderStream: null,
  chatRecorderChunks: [],
  chatRecorderLimitHit: false,
  chatRecognizer: null,
  user: null,
  users: [],
  demoModeAvailable: true,
  missionsFilter: "all",
  observationsFilter: "all",
  dialogMode: null,
  pendingAction: null,
  loading: true,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function toast(message, kind = "success") {
  const region = $("#toastRegion");
  const node = document.createElement("div");
  node.className = `toast ${kind === "error" ? "error" : ""}`;
  node.textContent = message;
  region.append(node);
  window.setTimeout(() => node.remove(), 4200);
}

function setApiState(connected) {
  const dot = $("#apiStateDot");
  const label = $("#apiStateText");
  dot.classList.toggle("is-online", connected);
  dot.classList.toggle("is-offline", !connected);
  label.textContent = connected ? t("connected") : t("disconnected");
}

function updateLastUpdated() {
  const value = new Intl.DateTimeFormat(getLanguage() === "zh-CN" ? "zh-CN" : getLanguage() === "ar" ? "ar" : "en-GB", {
    hour: "2-digit", minute: "2-digit",
  }).format(new Date());
  $("#lastUpdated").textContent = value;
}

async function loadWorkspace() {
  const results = await Promise.allSettled([
    api.health(), api.overview(), api.assets(), api.observations(), api.missions(),
    api.agents(), api.agentOrchestration(), api.audit(), api.settings(), api.safetyStatus(), api.modelStatus("default"), api.modelStatus("chat"), api.robotConnect(), api.capabilities(), api.maintenanceRuns(8), api.evidenceLedger(),
  ]);
  const [health, overview, assets, observations, missions, agents, agentOrchestration, audit, settings, safetyStatus, modelStatus, chatModelStatus, robotConnect, capabilities, maintenanceRuns, evidenceLedger] = results;
  const connected = health.status === "fulfilled";
  setApiState(connected);
  if (!connected) {
    const message = health.reason?.message || t("apiDisconnected");
    $("#loadingState").hidden = true;
    $("#pageRoot").hidden = false;
    $("#pageRoot").innerHTML = `<div class="empty-state">${escapeHtml(message)}<br>${escapeHtml(t("browserServerHint"))}<br><button class="btn btn-secondary" type="button" data-action="reload">${escapeHtml(t("retry"))}</button></div>`;
    state.loading = false;
    return;
  }
  state.health = fulfilled(health, {});
  state.overview = fulfilled(overview, {});
  state.assets = fulfilled(assets, []);
  state.observations = fulfilled(observations, []);
  state.missions = fulfilled(missions, []);
  state.agents = fulfilled(agents, []);
  state.agentOrchestration = fulfilled(agentOrchestration, {});
  state.audit = fulfilled(audit, []);
  state.settings = fulfilled(settings, {});
  state.safetyStatus = fulfilled(safetyStatus, { dispatch_inhibited: false, state: "DISPATCH_ENABLED", physical_estop_available: false });
  state.modelStatus = fulfilled(modelStatus, {});
  state.chatModelStatus = fulfilled(chatModelStatus, state.modelStatus || {});
  state.robotConnect = fulfilled(robotConnect, { adapters: [], integrations: [], robot_assets: [], summary: {} });
  state.capabilities = fulfilled(capabilities, { capabilities: { definitions: [] }, skills: { definitions: [] }, runtime_adapters: [] });
  state.maintenanceRuns = fulfilled(maintenanceRuns, { runs: [], summary: {} });
  state.evidenceLedger = fulfilled(evidenceLedger, { sources: [], claims: [], conflicts: [] });
  if (state.user?.role === "SUPERVISOR") {
    try { state.users = await api.users(); } catch { state.users = []; }
  } else { state.users = []; }
  state.loading = false;
  $("#loadingState").hidden = true;
  $("#pageRoot").hidden = false;
  updateMissionCounter();
  renderCurrentPage();
  updateLastUpdated();
  if (state.page === "agents") await loadAgentChat();
  if (state.page === "models" && state.user?.role === "SUPERVISOR") await loadModelManagement();
}

function fulfilled(result, fallback) {
  return result.status === "fulfilled" ? result.value : fallback;
}

async function loadModelManagement() {
  if (state.modelManagementLoading || state.user?.role !== "SUPERVISOR") return;
  state.modelManagementLoading = true;
  try {
    const [catalog, usage, agentRoutes, runtimeSettings, chatStatus] = await Promise.all([api.modelProviders(), api.modelUsage(), api.modelAgentRoutes(), api.modelRuntimeSettings(), api.modelStatus("chat")]);
    state.modelProviderCatalog = catalog || { providers: [], routes: {} };
    state.modelUsage = usage || { totals: {}, by_provider: [], recent: [] };
    state.modelAgentRoutes = agentRoutes?.routes || [];
    state.modelRuntimeSettings = runtimeSettings || {};
    state.chatModelStatus = chatStatus || state.chatModelStatus || {};
    for (const route of state.modelAgentRoutes) {
      if (!state.modelAgentRouteDrafts[route.role_key]) {
        state.modelAgentRouteDrafts[route.role_key] = { provider_id: route.provider_id, model_id: route.model_id };
      }
    }
    for (const [scope, route] of Object.entries(state.modelProviderCatalog.routes || {})) {
      if (!state.modelRouteDrafts[scope]) state.modelRouteDrafts[scope] = { provider_id: route.provider_id, model_id: route.model_id };
    }
    if (state.page === "models") renderCurrentPage();
  } catch (error) {
    state.modelManagementError = error.message;
  } finally { state.modelManagementLoading = false; }
}

async function saveProviderCredential() {
  const providerId = $("#modelCredentialProvider")?.value || "";
  const apiKeyInput = $("#modelCredentialApiKey");
  const baseUrl = $("#modelCredentialBaseUrl")?.value?.trim() || "";
  const apiKey = apiKeyInput?.value || "";
  if (!providerId) { toast(t("modelCredentialProviderRequired"), "error"); return; }
  const provider = state.modelProviderCatalog?.providers?.find((item) => item.id === providerId);
  if (provider?.key_required && !apiKey.trim()) { toast(t("modelCredentialKeyRequired"), "error"); apiKeyInput?.focus(); return; }
  try {
    const result = await api.saveProviderCredentials(providerId, apiKey, baseUrl);
    if (apiKeyInput) apiKeyInput.value = "";
    state.modelProviderCatalog = await api.modelProviders();
    const [roleRoutes, defaultStatus, chatStatus] = await Promise.all([
      api.modelAgentRoutes(), api.modelStatus("default"), api.modelStatus("chat"),
    ]);
    state.modelAgentRoutes = roleRoutes?.routes || [];
    state.modelStatus = defaultStatus || state.modelStatus;
    state.chatModelStatus = chatStatus || state.chatModelStatus;
    toast(t("modelCredentialSaved"), "success");
    renderCurrentPage();
  } catch (error) {
    if (apiKeyInput) apiKeyInput.value = "";
    toast(error.message, "error");
  }
}

async function removeProviderCredential(providerId) {
  if (!providerId) return;
  if (!window.confirm(t("modelCredentialRemoveConfirm"))) return;
  try {
    await api.removeProviderCredentials(providerId);
    state.modelProviderCatalog = await api.modelProviders();
    const [roleRoutes, defaultStatus, chatStatus] = await Promise.all([
      api.modelAgentRoutes(), api.modelStatus("default"), api.modelStatus("chat"),
    ]);
    state.modelAgentRoutes = roleRoutes?.routes || [];
    state.modelStatus = defaultStatus || state.modelStatus;
    state.chatModelStatus = chatStatus || state.chatModelStatus;
    state.modelProviderModels[providerId] = undefined;
    toast(t("modelCredentialRemoved"), "success");
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

function chooseProviderCredential(providerId) {
  state.modelCredentialProvider = providerId || "openai";
  renderCurrentPage();
  $("#modelCredentialApiKey")?.focus();
  $("#modelCredentialPanel")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function discoverModels(providerId) {
  try {
    const result = await api.listProviderModels(providerId);
    state.modelProviderModels[providerId] = result;
    renderCurrentPage();
    toast(`${result.models_listed || result.models?.length || 0} ${t("modelDiscoveredCount")}`);
  } catch (error) { toast(error.message, "error"); }
}

async function probeModelProvider(providerId, scope = "default") {
  try {
    state.modelProbe = await api.probeModelProvider(providerId || "", scope);
    renderCurrentPage();
    toast(`${state.modelProbe.status || "UNKNOWN"} · ${state.modelProbe.note || ""}`, state.modelProbe.reachable ? "success" : "error");
  } catch (error) { toast(error.message, "error"); }
}

async function testModelGeneration(scope) {
  const providerId = $(`[data-route-provider="${scope}"]`)?.value || "";
  const modelId = $(`[data-route-model="${scope}"]`)?.value?.trim() || "";
  if (!providerId || !modelId) { toast(t("modelRouteFieldsRequired"), "error"); return; }
  state.modelGenerationTests[scope] = { loading: true };
  renderCurrentPage();
  try {
    const result = await api.testModelGeneration(scope, providerId, modelId);
    state.modelGenerationTests[scope] = { ...result, loading: false };
    state.modelUsage = await api.modelUsage();
    toast(t("modelGenerationTestSucceeded"), "success");
  } catch (error) {
    state.modelGenerationTests[scope] = { loading: false, error: error.message };
    toast(error.message, "error");
  }
  renderCurrentPage();
}

async function activateModelProvider() {
  const providerId = $("#modelActivationProvider")?.value || "";
  const modelId = $("#modelActivationModel")?.value?.trim() || "";
  const enableAgentModels = Boolean($("#modelEnableAgentTeam")?.checked);
  if (!providerId || !modelId) { toast(t("modelActivationFieldsRequired"), "error"); return; }
  if (enableAgentModels && !window.confirm(t("modelActivationTeamConfirm"))) return;
  state.modelActivationLoading = true;
  state.modelActivationResult = null;
  renderCurrentPage();
  try {
    const result = await api.activateModelProvider(providerId, modelId, enableAgentModels);
    state.modelActivationResult = { success: true, ...result };
    const [catalog, usage, routes, runtime, defaultStatus, chatStatus] = await Promise.all([
      api.modelProviders(), api.modelUsage(), api.modelAgentRoutes(), api.modelRuntimeSettings(),
      api.modelStatus("default"), api.modelStatus("chat"),
    ]);
    state.modelProviderCatalog = catalog || state.modelProviderCatalog;
    state.modelUsage = usage || state.modelUsage;
    state.modelAgentRoutes = routes?.routes || state.modelAgentRoutes;
    state.modelRuntimeSettings = runtime || {};
    state.modelStatus = defaultStatus || {};
    state.chatModelStatus = chatStatus || {};
    for (const [scope, route] of Object.entries(state.modelProviderCatalog?.routes || {})) {
      state.modelRouteDrafts[scope] = { provider_id: route.provider_id, model_id: route.model_id };
    }
    toast(t("modelActivationSucceeded"), "success");
  } catch (error) {
    state.modelActivationResult = { success: false, error: error.message };
    toast(`${t("modelActivationFailed")}: ${error.message}`, "error");
  } finally {
    state.modelActivationLoading = false;
    renderCurrentPage();
  }
}

async function saveModelRoute(scope) {
  const providerId = $(`[data-route-provider="${scope}"]`)?.value || "";
  const modelId = $(`[data-route-model="${scope}"]`)?.value?.trim() || "";
  if (!providerId || !modelId) { toast(t("modelRouteFieldsRequired"), "error"); return; }
  try {
    const result = await api.selectModelRoute(scope, providerId, modelId);
    if (state.modelProviderCatalog?.routes) state.modelProviderCatalog.routes[scope] = result;
    state.modelRouteDrafts[scope] = { provider_id: result.provider_id, model_id: result.model_id };
    const [defaultStatus, chatStatus, catalog] = await Promise.all([
      api.modelStatus("default"), api.modelStatus("chat"), api.modelProviders(),
    ]);
    state.modelStatus = defaultStatus || state.modelStatus;
    state.chatModelStatus = chatStatus || state.chatModelStatus;
    state.modelProviderCatalog = catalog || state.modelProviderCatalog;
    toast(t("modelRouteSaved"));
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

async function saveAgentModelRoute(roleKey) {
  const providerId = $(`[data-agent-route-provider="${roleKey}"]`)?.value || "";
  const modelId = $(`[data-agent-route-model="${roleKey}"]`)?.value?.trim() || "";
  if (!providerId || !modelId) { toast(t("modelAgentRouteFieldsRequired"), "error"); return; }
  try {
    const result = await api.selectModelAgentRoute(roleKey, providerId, modelId);
    state.modelAgentRouteDrafts[roleKey] = { provider_id: result.provider_id, model_id: result.model_id };
    const routes = await api.modelAgentRoutes();
    state.modelAgentRoutes = routes?.routes || [];
    toast(t("modelAgentRouteSaved"), "success");
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

async function resetAgentModelRoute(roleKey) {
  if (!roleKey || !window.confirm(t("modelAgentRouteResetConfirm"))) return;
  try {
    const result = await api.resetModelAgentRoute(roleKey);
    state.modelAgentRouteDrafts[roleKey] = { provider_id: result.provider_id, model_id: result.model_id };
    const routes = await api.modelAgentRoutes();
    state.modelAgentRoutes = routes?.routes || [];
    toast(t("modelAgentRouteReset"), "success");
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

async function refreshData() {
  const results = await Promise.allSettled([
    api.health(), api.overview(), api.assets(), api.observations(), api.missions(), api.agents(), api.agentOrchestration(), api.audit(), api.settings(), api.safetyStatus(), api.modelStatus("default"), api.modelStatus("chat"), api.robotConnect(), api.capabilities(), api.maintenanceRuns(8), api.evidenceLedger(),
  ]);
  const [health, overview, assets, observations, missions, agents, agentOrchestration, audit, settings, safetyStatus, modelStatus, chatModelStatus, robotConnect, capabilities, maintenanceRuns, evidenceLedger] = results;
  const expired = results.find((item) => item.status === "rejected" && item.reason?.status === 401);
  if (expired) {
    state.user = null;
    showAuthGate("login");
    throw new Error(t("authSessionExpired"));
  }
  const anyOk = results.some((item) => item.status === "fulfilled");
  setApiState(anyOk);
  if (!anyOk) throw new Error(t("apiDisconnected"));
  state.health = fulfilled(health, state.health || {});
  state.overview = fulfilled(overview, state.overview || {});
  state.assets = fulfilled(assets, state.assets);
  state.observations = fulfilled(observations, state.observations);
  state.missions = fulfilled(missions, state.missions);
  state.agents = fulfilled(agents, state.agents);
  state.agentOrchestration = fulfilled(agentOrchestration, state.agentOrchestration || {});
  state.audit = fulfilled(audit, state.audit);
  state.settings = fulfilled(settings, state.settings || {});
  state.safetyStatus = fulfilled(safetyStatus, state.safetyStatus || { dispatch_inhibited: false, state: "DISPATCH_ENABLED", physical_estop_available: false });
  state.modelStatus = fulfilled(modelStatus, state.modelStatus || {});
  state.chatModelStatus = fulfilled(chatModelStatus, state.chatModelStatus || state.modelStatus || {});
  state.robotConnect = fulfilled(robotConnect, state.robotConnect || { adapters: [], integrations: [], robot_assets: [], summary: {} });
  state.capabilities = fulfilled(capabilities, state.capabilities || { capabilities: { definitions: [] }, skills: { definitions: [] }, runtime_adapters: [] });
  state.maintenanceRuns = fulfilled(maintenanceRuns, state.maintenanceRuns || { runs: [], summary: {} });
  state.evidenceLedger = fulfilled(evidenceLedger, state.evidenceLedger || { sources: [], claims: [], conflicts: [] });
  updateMissionCounter();
  renderCurrentPage();
  updateLastUpdated();
}

async function loadAgentChat() {
  if (state.agentChatLoading) return;
  state.agentChatLoading = true;
  try {
    const [profiles, conversations, memory] = await Promise.all([api.agentChatProfiles(), api.agentChatConversations(), api.agentChatMemory()]);
    state.agentChatProfiles = profiles || [];
    state.agentChatConversations = conversations || [];
    state.agentChatMemory = memory || [];
    const selectedId = state.agentChatCurrent?.id;
    const selectedExists = selectedId && state.agentChatConversations.some((item) => item.id === selectedId);
    if (selectedExists) {
      state.agentChatCurrent = await api.agentChatConversation(selectedId);
    } else if (state.agentChatConversations.length) {
      state.agentChatCurrent = await api.agentChatConversation(state.agentChatConversations[0].id);
    } else {
      state.agentChatCurrent = await api.createAgentChatConversation("team");
      state.agentChatConversations = await api.agentChatConversations();
    }
    state.agentChatError = "";
    if (state.page === "agents") {
      renderCurrentPage();
      scrollChatToBottom();
    }
  } catch (error) {
    state.agentChatError = error.message;
    throw error;
  } finally { state.agentChatLoading = false; }
}

function scrollChatToBottom() {
  const node = $("#agentChatMessages");
  if (node) node.scrollTop = node.scrollHeight;
}

async function discardPendingChatAttachments() {
  const pending = [...(state.agentChatDraftAttachments || [])];
  state.agentChatDraftAttachments = [];
  await Promise.allSettled(pending.map((item) => api.discardAgentAttachment(item.id)));
}

async function createAgentChat() {
  const profile = state.agentChatCurrent?.agent_key || "team";
  await discardPendingChatAttachments();
  try {
    state.agentChatCurrent = await api.createAgentChatConversation(profile);
    state.agentChatConversations = await api.agentChatConversations();
    state.agentChatDraft = "";
    state.agentChatDraftAttachments = [];
    state.agentChatError = "";
    renderCurrentPage();
    scrollChatToBottom();
  } catch (error) { toast(error.message, "error"); }
}

async function deleteAgentChat(id) {
  if (!id || !window.confirm(t("chatDeleteConfirm"))) return;
  try {
    await api.deleteAgentChatConversation(id);
    if (state.agentChatCurrent?.id === id) {
      state.agentChatCurrent = null;
      state.agentChatDraft = "";
      state.agentChatDraftAttachments = [];
    }
    state.agentChatConversations = await api.agentChatConversations();
    if (state.agentChatConversations.length) {
      state.agentChatCurrent = await api.agentChatConversation(state.agentChatConversations[0].id);
    } else {
      state.agentChatCurrent = await api.createAgentChatConversation("team");
      state.agentChatConversations = await api.agentChatConversations();
    }
    renderCurrentPage();
    toast(t("chatConversationDeleted"));
  } catch (error) { toast(error.message, "error"); }
}

async function selectAgentChat(id) {
  try {
    state.agentChatBusy = true;
    await discardPendingChatAttachments();
    renderCurrentPage();
    state.agentChatCurrent = await api.agentChatConversation(id);
    state.agentChatDraft = "";
    state.agentChatDraftAttachments = [];
    state.agentChatError = "";
    renderCurrentPage();
    scrollChatToBottom();
  } catch (error) { toast(error.message, "error"); }
  finally { state.agentChatBusy = false; if (state.page === "agents") renderCurrentPage(); }
}

async function sendAgentChat() {
  const conversationId = state.agentChatCurrent?.id;
  const composer = $("#agentChatComposer");
  const content = composer?.value ?? state.agentChatDraft ?? "";
  const attachmentIds = (state.agentChatDraftAttachments || []).map((item) => item.id);
  if (!conversationId) { toast(t("chatNoConversation"), "error"); return; }
  if (!content.trim() && !attachmentIds.length) { toast(t("chatEmptyPrompt") || t("chatNoConversation"), "error"); return; }
  state.agentChatDraft = content;
  state.agentChatBusy = true;
  state.agentChatError = "";
  renderCurrentPage();
  try {
    state.agentChatCurrent = await api.sendAgentChatMessage(conversationId, content, attachmentIds);
    state.agentChatConversations = await api.agentChatConversations();
    state.agentChatDraft = "";
    state.agentChatDraftAttachments = [];
    toast(t("chatSent"));
  } catch (error) {
    state.agentChatError = error.message;
    toast(error.message, "error");
  } finally {
    state.agentChatBusy = false;
    renderCurrentPage();
    scrollChatToBottom();
  }
}

async function runAgentTeamFromChat() {
  const conversationId = state.agentChatCurrent?.id;
  if (!conversationId || state.agentChatBusy || state.agentChatTeamBusy) return;
  if (state.user?.role === "DEMO") { toast(t("teamRunDemoBlocked"), "error"); return; }
  state.agentChatTeamBusy = true;
  state.agentChatError = "";
  renderCurrentPage();
  try {
    const plan = await api.previewAgentTeamPlan(conversationId);
    const names = [
      ...(plan.specialists || []).map((item) => `• ${item.name}${item.reason ? ` — ${item.reason}` : ""}`),
      ...(plan.external_advisors || []).map((item) => `• ${item.name} (external advisory; ${item.mode || "configured mode"})`),
    ].join("\n");
    const images = Number(plan.attached_images || 0) > 0 ? `\n\n${t("teamRunImageNote", { count: plan.attached_images })}` : "";
    const plannerNote = plan.planner_preview_mode === "AGENT_MODELS_DISABLED"
      ? t("teamRunAgentModelsDisabled")
      : plan.planner_preview_mode === "DYNAMIC_PLANNING_DISABLED"
        ? t("teamRunDynamicPlanningDisabled")
        : plan.planner_preview_mode === "MODEL_ASSISTED_ON_RUN"
          ? t("teamRunModelPlannerAvailable") : t("teamRunPlannerFallback");
    const replanningNote = plan.planner_preview_mode === "AGENT_MODELS_DISABLED"
      ? t("teamRunReplanningDisabled")
      : plan.dynamic_replanning_available
        ? t("teamRunReplanLimit", { count: Number(plan.dynamic_followup_limit || 0) })
        : t("teamRunReplanningUnavailable");
    const budgetNote = t("teamRunModelCallCeiling", { count: Number(plan.model_call_limit || 10) });
    const parallelismNote = t("teamRunParallelism", { count: Number(plan.max_parallelism || 4) });
    const disclosure = t("teamRunDataDisclosure");
    const confirmed = window.confirm(`${t("teamRunConfirmTitle")}\n\n${names}${images}\n\n${plannerNote}\n${replanningNote}\n${parallelismNote}\n${budgetNote}\n\n${plan.cost_notice || t("teamRunCostNote")}\n\n${disclosure}\n\n${t("teamRunAdvisoryOnly")}`);
    if (!confirmed) return;
    const result = await api.runAgentTeamReview(conversationId);
    state.agentChatCurrent = await api.agentChatConversation(conversationId);
    state.agentChatConversations = await api.agentChatConversations();
    state.agentChatMemory = await api.agentChatMemory();
    const completed = result.summary?.specialists_completed || 0;
    toast(`${t("teamRunFinished")} · ${completed}/${result.summary?.specialists_planned || 0}` , result.status === "COMPLETED" ? "success" : "error");
  } catch (error) {
    state.agentChatError = error.message;
    toast(error.message, "error");
  } finally {
    state.agentChatTeamBusy = false;
    renderCurrentPage();
    scrollChatToBottom();
  }
}

async function saveAgentMessageToMemory(messageId) {
  const message = (state.agentChatCurrent?.messages || []).find((item) => item.id === messageId);
  if (!message || message.role !== "assistant") return;
  const suggested = String(message.content || "").replace(/\s+/g, " ").slice(0, 90);
  const title = window.prompt(t("memoryTitlePrompt"), suggested || t("memoryDefaultTitle"));
  if (title === null) return;
  try {
    const record = await api.saveAgentMemory({
      title: title.trim(), content: message.content,
      conversation_id: state.agentChatCurrent.id, message_id: message.id,
      tags: message.metadata?.collaboration_run_id ? ["team-review", "advisory"] : ["chat", "advisory"],
    });
    state.agentChatMemory = [record, ...(state.agentChatMemory || []).filter((item) => item.id !== record.id)];
    renderCurrentPage();
    toast(t("memorySaved"));
  } catch (error) { toast(error.message, "error"); }
}

async function deleteAgentMemory(id) {
  if (!id || !window.confirm(t("memoryDeleteConfirm"))) return;
  try {
    await api.deleteAgentMemory(id);
    state.agentChatMemory = (state.agentChatMemory || []).filter((item) => item.id !== id);
    renderCurrentPage();
    toast(t("memoryDeleted"));
  } catch (error) { toast(error.message, "error"); }
}

async function uploadAgentChatFiles(files) {
  const conversationId = state.agentChatCurrent?.id;
  if (!conversationId) { toast(t("chatNoConversation"), "error"); return false; }
  const list = [...files].filter((file) => file && file.size > 0);
  if (!list.length) return false;
  if (list.length + state.agentChatDraftAttachments.length > 4) {
    toast(t("chatUploadLimit"), "error");
    return false;
  }
  const mediaKind = (file) => file.type.startsWith("image/") || /\.(png|jpe?g|webp|gif)$/i.test(file.name) ? "IMAGE"
    : file.type.startsWith("audio/") || /\.(webm|ogg|wav|mp3|m4a|mp4)$/i.test(file.name) ? "AUDIO" : "UNSUPPORTED";
  for (const file of list) {
    const kind = mediaKind(file);
    const limit = kind === "IMAGE" ? 5 * 1024 * 1024 : kind === "AUDIO" ? 15 * 1024 * 1024 : 0;
    if (!limit || file.size > limit) {
      toast(t("chatUploadFailed") + " " + file.name, "error");
      return false;
    }
  }
  const existingImageBytes = state.agentChatDraftAttachments.filter((item) => item.media_kind === "IMAGE").reduce((sum, item) => sum + Number(item.size_bytes || 0), 0);
  const newImageBytes = list.filter((file) => mediaKind(file) === "IMAGE").reduce((sum, file) => sum + file.size, 0);
  if (existingImageBytes + newImageBytes > 8 * 1024 * 1024) {
    toast(t("chatUploadLimit"), "error");
    return false;
  }
  state.agentChatBusy = true;
  renderCurrentPage();
  const newlyUploaded = [];
  try {
    for (const file of list) {
      const uploaded = await api.uploadAgentAttachment(conversationId, file);
      newlyUploaded.push(uploaded);
      state.agentChatDraftAttachments.push(uploaded);
    }
    state.agentChatError = "";
    return true;
  } catch (error) {
    for (const item of newlyUploaded) {
      try { await api.discardAgentAttachment(item.id); } catch { /* server-side 24h cleanup is the fallback */ }
    }
    const uploadedIds = new Set(newlyUploaded.map((item) => item.id));
    state.agentChatDraftAttachments = state.agentChatDraftAttachments.filter((item) => !uploadedIds.has(item.id));
    state.agentChatError = error.message;
    toast(`${t("chatUploadFailed")} ${error.message}`, "error");
    return false;
  } finally {
    state.agentChatBusy = false;
    renderCurrentPage();
  }
}

async function removeChatDraftAttachment(id) {
  try {
    await api.discardAgentAttachment(id);
    state.agentChatDraftAttachments = state.agentChatDraftAttachments.filter((item) => item.id !== id);
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

async function transcribeChatAttachment(id) {
  try {
    const result = await api.transcribeAgentAttachment(id);
    const composer = $("#agentChatComposer");
    state.agentChatDraft = [state.agentChatDraft || composer?.value || "", result.text].filter(Boolean).join("\n");
    state.agentChatDraftAttachments = (state.agentChatDraftAttachments || []).map((item) => item.id === id ? { ...item, transcribed: true } : item);
    state.agentChatCurrent = await api.agentChatConversation(state.agentChatCurrent.id);
    renderCurrentPage();
    $("#agentChatComposer")?.focus();
    toast(t("chatTranscriptAdded"));
  } catch (error) { toast(error.message, "error"); }
}

async function toggleChatRecording() {
  if (state.chatRecorder?.state === "recording") {
    state.chatRecorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    toast(t("chatRecordingUnsupported"), "error"); return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const preferred = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/webm", "audio/ogg"];
    const mimeType = preferred.find((item) => MediaRecorder.isTypeSupported?.(item));
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    state.chatRecorderStream = stream;
    state.chatRecorderChunks = [];
    state.chatRecorderLimitHit = false;
    state.chatRecorder = recorder;
    let recordedBytes = 0;
    let limitReached = false;
    recorder.addEventListener("dataavailable", (event) => {
      if (!event.data?.size) return;
      recordedBytes += event.data.size;
      if (recordedBytes > 15 * 1024 * 1024) {
        limitReached = true;
        state.chatRecorderLimitHit = true;
        if (recorder.state === "recording") recorder.stop();
        return;
      }
      state.chatRecorderChunks.push(event.data);
    });
    recorder.addEventListener("stop", async () => {
      const blob = new Blob(state.chatRecorderChunks, { type: recorder.mimeType || "audio/webm" });
      stream.getTracks().forEach((track) => track.stop());
      state.chatRecorder = null;
      state.chatRecorderStream = null;
      state.chatRecorderChunks = [];
      state.agentChatRecording = false;
      state.chatRecorderLimitHit = false;
      if (limitReached || blob.size > 15 * 1024 * 1024) {
        toast(t("chatRecordingTooLarge"), "error");
        renderCurrentPage();
        return;
      }
      const extension = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
      const file = new File([blob], `voice-note-${Date.now()}.${extension}`, { type: blob.type || "audio/webm" });
      const uploaded = await uploadAgentChatFiles([file]);
      if (uploaded) toast(t("chatRecordingSaved"));
    });
    recorder.start(500);
    state.agentChatRecording = true;
    renderCurrentPage();
    toast(t("chatRecordingStarted"));
  } catch (error) {
    toast(`${t("chatMicPermission")} ${error.name || ""}`, "error");
  }
}

function startChatDictation() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) { toast(t("chatDictationUnsupported"), "error"); return; }
  try {
    const recognition = new Recognition();
    recognition.lang = getLanguage() === "ar" ? "ar-DZ" : getLanguage() === "zh-CN" ? "zh-CN" : "en-US";
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      let finalText = "";
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        if (event.results[index].isFinal) finalText += event.results[index][0].transcript;
      }
      if (finalText) {
        const composer = $("#agentChatComposer");
        state.agentChatDraft = [state.agentChatDraft || composer?.value || "", finalText.trim()].filter(Boolean).join(" ");
        if (composer) composer.value = state.agentChatDraft;
      }
    };
    recognition.onerror = () => toast(t("chatMicPermission"), "error");
    recognition.onend = () => { state.chatRecognizer = null; };
    state.chatRecognizer = recognition;
    recognition.start();
    toast(t("chatDictationStarted"));
  } catch (error) { toast(`${t("chatDictationUnsupported")} ${error.message || ""}`, "error"); }
}

function speakAgentMessage(id) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
    toast(t("chatSpeechOutputUnavailable"), "error"); return;
  }
  const message = (state.agentChatCurrent?.messages || []).find((item) => item.id === id);
  if (!message) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(message.content);
  const spokenText = String(message.content || "");
  utterance.lang = /[\u0600-\u06FF]/.test(spokenText) ? "ar" : /[\u4E00-\u9FFF]/.test(spokenText) ? "zh-CN" : getLanguage() === "ar" ? "ar" : getLanguage() === "zh-CN" ? "zh-CN" : "en-US";
  window.speechSynthesis.speak(utterance);
}

async function changeChatAgent(agentKey) {
  if (!state.agentChatCurrent) return;
  try {
    state.agentChatCurrent = await api.updateAgentChatAgent(state.agentChatCurrent.id, agentKey);
    state.agentChatConversations = await api.agentChatConversations();
    renderCurrentPage();
  } catch (error) { toast(error.message, "error"); }
}

function updateMissionCounter() {
  const count = (state.missions || []).filter((mission) => mission.status === "WAITING_APPROVAL").length;
  $("#missionNavCount").textContent = String(count);
  $("#missionNavCount").hidden = count === 0;
}

function renderCurrentPage() {
  document.body.dataset.role = state.user?.role || "";
  $("#pageRoot").innerHTML = renderPage(state.page, state);
  applyObservationSearchFilter();
  updateSidebarNavigation($("#sidebar"), state.page);
  const breadcrumbKey = {
    overview: "navOverview", assets: "navAssets", missions: "navMissions", observations: "navObservations", evidence: "navEvidence",
    "robot-connect": "navRobotConnect", capabilities: "navCapabilities", agents: "navAgents", models: "navModels", safety: "navSafety", activity: "navActivity", settings: "navSettings",
  }[state.page] || "navOverview";
  $("#breadcrumbCurrent").textContent = t(breadcrumbKey);
}

function applyObservationSearchFilter() {
  const input = $("#observationSearch");
  if (!input) return;
  const query = input.value.trim().toLocaleLowerCase();
  const cards = $$("#observationCards .observation-card");
  let visible = 0;
  cards.forEach((card) => {
    const matches = !query || (card.dataset.search || card.textContent).toLocaleLowerCase().includes(query);
    card.hidden = !matches;
    if (matches) visible += 1;
  });
  const count = $("#observationVisibleCount");
  if (count) count.textContent = `${visible} / ${cards.length}`;
  const noMatches = $("#noObservationMatches");
  const hasAnyObservations = (state.observations || []).length > 0;
  if (noMatches) noMatches.hidden = visible > 0 || !hasAnyObservations;
}

function openSafetyInhibitDialog(enabled) {
  const title = enabled ? t("enableDispatchInhibit") : t("releaseDispatchInhibit");
  const warning = enabled ? t("enableInhibitConfirm") : t("releaseInhibitConfirm");
  showDialog(
    title,
    `<div class="warning-card"><strong>${t("softwareInhibitTitle")}</strong><p>${warning}</p><p>${t("physicalEstopSeparate")}</p></div>
     <div class="form-field"><label for="safetyInhibitReason">${t("inhibitReason")}</label><textarea id="safetyInhibitReason" rows="4" maxlength="500" required placeholder="${escapeHtml(t("inhibitReasonHint"))}"></textarea></div>`,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn ${enabled ? "btn-danger" : "btn-moss"}" data-action="confirm-safety-inhibit">${escapeHtml(t("confirm"))}</button>`,
    "safety-inhibit",
  );
  state.pendingAction = { enabled };
}

async function performSafetyInhibit() {
  const enabled = Boolean(state.pendingAction?.enabled);
  const reason = $("#safetyInhibitReason")?.value?.trim() || "";
  if (reason.length < 6) { toast(t("inhibitReasonRequired"), "error"); return; }
  try {
    state.safetyStatus = await api.setDispatchInhibit(enabled, reason);
    closeDialog();
    toast(enabled ? t("softwareInhibitEnabled") : t("softwareInhibitReleased"), enabled ? "error" : "success");
    await refreshData();
    navigate("safety");
  } catch (error) { toast(error.message, "error"); }
}

function openSensorIngressGuide() {
  showDialog(
    t("sensorIngressGuideTitle"),
    sensorIngressGuideDialog(),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("close"))}</button>`,
    "sensor-ingress-guide",
  );
}

function navigate(page) {
  const valid = ["overview", "assets", "robot-connect", "capabilities", "missions", "observations", "evidence", "agents", "models", "safety", "activity", "settings"];
  const nextPage = valid.includes(page) ? page : "overview";
  if (state.page === "agents" && nextPage !== "agents") {
    if (state.chatRecorder?.state === "recording") state.chatRecorder.stop();
    if (state.chatRecognizer) { try { state.chatRecognizer.stop(); } catch { /* recognizer may already be stopped */ } }
  }
  state.page = nextPage;
  if (location.hash !== `#/${state.page}`) history.replaceState(null, "", `#/${state.page}`);
  if (state.page === "missions") state.missionsFilter = "all";
  renderCurrentPage();
  closeSidebar();
  $("#mainContent").focus({ preventScroll: true });
  if (state.page === "agents") loadAgentChat().catch((error) => { state.agentChatError = error.message; renderCurrentPage(); });
  if (state.page === "models" && state.user?.role === "SUPERVISOR") loadModelManagement();
}

function showDialog(title, body, actions, mode) {
  const dialog = $("#appDialog");
  $("#dialogTitle").textContent = title;
  $("#dialogBody").innerHTML = body;
  $("#dialogActions").innerHTML = actions;
  state.dialogMode = mode;
  if (!dialog.open) dialog.showModal();
}

function closeDialog() {
  const dialog = $("#appDialog");
  if (dialog.open) dialog.close();
  dialog.classList.remove("robot-assessment-dialog");
  state.dialogMode = null;
  state.pendingAction = null;
}

function openAgentCandidateDialog() {
  showDialog(
    t("registerAgentCandidate"),
    agentCandidateDialog(),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn btn-moss">${escapeHtml(t("saveCandidate"))}</button>`,
    "register-agent-candidate",
  );
  window.setTimeout(() => $("#agentCandidateName")?.focus(), 30);
}

function openUserDialog() {
  showDialog(
    t("authNewUser"),
    `<div class="form-grid">
      <div class="form-field"><label for="newUserDisplayName">${t("authDisplayName")}</label><input id="newUserDisplayName" maxlength="80" autocomplete="off"></div>
      <div class="form-field"><label for="newUserUsername">${t("authUsername")}</label><input id="newUserUsername" maxlength="48" autocomplete="off" required></div>
      <div class="form-field"><label for="newUserPassword">${t("authPassword")}</label><input id="newUserPassword" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></div>
      <div class="form-field"><label for="newUserRole">${t("authRole")}</label><select id="newUserRole"><option value="OPERATOR">${t("authRoleOperator")}</option><option value="SUPERVISOR">${t("authRoleSupervisor")}</option></select></div>
    </div><p class="form-hint">${t("authPasswordPolicy")}</p>`,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn btn-moss">${escapeHtml(t("authCreateOperator"))}</button>`,
    "create-user",
  );
}

function openOwnPasswordDialog() {
  showDialog(
    t("authChangePasswordTitle"),
    `<div class="form-field"><label for="currentOwnPassword">${t("authCurrentPassword")}</label><input id="currentOwnPassword" type="password" autocomplete="current-password" required></div>
      <div class="form-field"><label for="newOwnPassword">${t("authNewPassword")}</label><input id="newOwnPassword" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></div>
      <div class="form-field"><label for="confirmOwnPassword">${t("authConfirmPassword")}</label><input id="confirmOwnPassword" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></div>
      <p class="form-hint">${t("authPasswordPolicy")}</p>`,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn btn-moss">${escapeHtml(t("authChangePassword"))}</button>`,
    "change-own-password",
  );
}

function openUserPasswordDialog(userId) {
  const user = (state.users || []).find((item) => item.id === userId);
  if (!user || state.user?.role !== "SUPERVISOR" || user.id === state.user.id) return;
  showDialog(
    t("authResetPasswordTitle"),
    `<p class="form-hint">${escapeHtml(user.display_name || user.username)} · ${t("authResetPasswordNote")}</p>
      <div class="form-field"><label for="resetUserPassword">${t("authPassword")}</label><input id="resetUserPassword" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></div>
      <p class="form-hint">${t("authPasswordPolicy")}</p>`,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn btn-moss">${escapeHtml(t("authResetPassword"))}</button>`,
    "reset-user-password",
  );
  state.pendingAction = { userId };
}

function openAssetDialog() {
  showDialog(
    t("addAssetTitle"),
    registerAssetDialog(),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn">${escapeHtml(t("saveAsset"))}</button>`,
    "register-asset",
  );
  window.setTimeout(() => $("#assetNameInput")?.focus(), 30);
}

function openRobotAdapterDialog() {
  showDialog(
    t("registerAdapter"),
    robotAdapterDialog(),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn">${escapeHtml(t("save"))}</button>`,
    "register-robot-adapter",
  );
  window.setTimeout(() => $("#robotAdapterName")?.focus(), 30);
}

function openRobotIntegrationDialog(adapterId) {
  const adapter = state.robotConnect?.adapters?.find((item) => item.id === adapterId);
  const assets = state.robotConnect?.robot_assets || [];
  if (!adapter || !assets.length) { toast(t("noRobotAssets"), "error"); return; }
  showDialog(
    t("addIntegration"),
    robotIntegrationDialog(adapter, assets),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn">${escapeHtml(t("save"))}</button>`,
    "create-robot-integration",
  );
  state.pendingAction = { adapterId };
}

function openRobotAssessmentDialog(integrationId) {
  const integration = state.robotConnect?.integrations?.find((item) => item.id === integrationId);
  if (!integration) return;
  showDialog(
    t("acceptanceGate"),
    robotAssessmentDialog(integration),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="submit" class="btn">${escapeHtml(t("saveAssessment"))}</button>`,
    "assess-robot-integration",
  );
  state.pendingAction = { integrationId };
  $("#appDialog").classList.add("robot-assessment-dialog");
}

function openRobotReviewDialog(integrationId) {
  const integration = state.robotConnect?.integrations?.find((item) => item.id === integrationId);
  if (!integration) return;
  showDialog(
    t("reviewAssessment"),
    robotReviewDialog(integration),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn btn-danger" data-action="reject-robot-integration" data-id="${escapeHtml(integrationId)}">${escapeHtml(t("rejectAssessment"))}</button><button type="button" class="btn btn-moss" data-action="approve-robot-integration" data-id="${escapeHtml(integrationId)}">${escapeHtml(t("approveAssessment"))}</button>`,
    "review-robot-integration",
  );
  state.pendingAction = { integrationId };
}

async function performRobotReview(integrationId, decision) {
  const reason = $("#robotReviewReason")?.value?.trim() || "";
  if (!reason) { toast(t("reviewReasonRequired"), "error"); return; }
  try {
    await api.reviewRobotIntegration(integrationId, decision, reason);
    closeDialog();
    toast(t("reviewRecorded"));
    await refreshData();
  } catch (error) { toast(error.message, "error"); }
}

function openDecisionDialog(action, missionId) {
  const isApprove = action === "approve";
  const title = isApprove ? t("approve") : t("reject");
  const label = isApprove ? t("approvalReason") : t("rejectionReason");
  const suggestion = isApprove ? t("defaultApprovalReason") : t("defaultRejectionReason");
  showDialog(
    `${t("confirmTitle")} · ${title}`,
    `<div class="form-field"><label for="decisionReason">${escapeHtml(label)}</label><textarea id="decisionReason" rows="3" maxlength="500" placeholder="${escapeHtml(suggestion)}"></textarea></div>`,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn ${isApprove ? "btn-moss" : "btn-danger"}" data-action="confirm-decision">${escapeHtml(t("yesContinue"))}</button>`,
    "decision",
  );
  state.pendingAction = { action, missionId };
}

async function openDispatchDialog(missionId) {
  try {
    const preflight = await api.missionPreflight(missionId);
    const actions = preflight.can_dispatch
      ? `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn btn-moss" data-action="confirm-dispatch">${escapeHtml(t("dispatch"))}</button>`
      : `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("close"))}</button>`;
    showDialog(t("preflightTitle"), preflightDialog(preflight), actions, "dispatch");
    state.pendingAction = { missionId };
  } catch (error) {
    toast(error.message, "error");
  }
}

async function openMissionDetail(missionId) {
  try {
    const mission = await api.mission(missionId);
    showDialog(
      `${t("missionDetail")} · ${mission.id}`,
      missionDialog(mission),
      `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("close"))}</button>${mission.status === "UNKNOWN" ? `<button type="button" class="btn btn-danger" data-action="open-reconciliation" data-id="${escapeHtml(missionId)}">${escapeHtml(t("reconcileOutcome"))}</button>` : ""}`,
      "mission-detail",
    );
  } catch (error) { toast(error.message, "error"); }
}

async function performDecision() {
  const action = state.pendingAction;
  if (!action) return;
  const reason = $("#decisionReason")?.value?.trim() || (action.action === "approve" ? t("defaultApprovalReason") : t("defaultRejectionReason"));
  try {
    if (action.action === "approve") {
      await api.approveMission(action.missionId, reason);
      toast(t("missionApproved"));
    } else {
      await api.rejectMission(action.missionId, reason);
      toast(t("missionRejected"));
    }
    closeDialog();
    await refreshData();
  } catch (error) { toast(error.message, "error"); }
}

function openReconciliationDialog(missionId) {
  const mission = state.missions?.find((item) => item.id === missionId);
  if (mission && mission.status !== "UNKNOWN") { toast(t("reconciliationOnlyUnknown"), "error"); return; }
  showDialog(
    t("reconciliationTitle"),
    reconciliationDialog(),
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn btn-danger" data-action="confirm-reconciliation">${escapeHtml(t("recordReconciliation"))}</button>`,
    "reconcile-mission",
  );
  state.pendingAction = { missionId };
}

async function performReconciliation() {
  const missionId = state.pendingAction?.missionId;
  if (!missionId) return;
  const action = $("#reconciliationAction")?.value || "KEEP_UNKNOWN";
  const reason = $("#reconciliationReason")?.value?.trim() || "";
  const evidence_ref = $("#reconciliationEvidenceRef")?.value?.trim() || "";
  if (!reason) { toast(t("reconciliationReasonRequired"), "error"); return; }
  if (action !== "KEEP_UNKNOWN" && !evidence_ref) { toast(t("reconciliationEvidenceRequired"), "error"); return; }
  try {
    const result = await api.reconcileMission(missionId, { action, reason, evidence_ref });
    closeDialog();
    toast(result.status === "UNKNOWN" ? t("reconciliationKeptUnknown") : t("reconciliationRecorded"));
    await refreshData();
    await openMissionDetail(missionId);
  } catch (error) { toast(error.message, "error"); }
}

async function performDispatch() {
  const missionId = state.pendingAction?.missionId;
  if (!missionId) return;
  try {
    const result = await api.dispatchMission(missionId);
    closeDialog();
    if (result.dispatch_outcome === "PRECHECK_BLOCKED") {
      toast(t("dispatchPreflightBlocked"), "error");
    } else if (result.status === "UNKNOWN" || result.dispatch_outcome === "UNKNOWN") {
      toast(t("dispatchUnknown"), "error");
    } else if (result.dispatch_outcome === "REJECTED") {
      toast(t("dispatchRejected"), "error");
    } else if (result.dispatch_replayed) {
      toast(t("dispatchReplay"));
    } else {
      toast(t("missionDispatched"));
    }
    await refreshData();
    await openMissionDetail(missionId);
  } catch (error) { toast(error.message, "error"); }
}

async function performSimulatorAdvance(commandId, missionId, sequenceNo) {
  if (!commandId || !missionId || !sequenceNo) return;
  try {
    const result = await api.advanceSimulator(commandId, Number(sequenceNo));
    if (result.status === "RUNNING") toast(t("simulatorStepRunning"));
    else if (result.status === "COMPLETED") toast(t("simulatorStepCompleted"));
    else if (result.status === "FAILED") toast(t("simulatorStepFailed"), "error");
    await refreshData();
    await openMissionDetail(missionId);
  } catch (error) { toast(error.message, "error"); }
}

function openEvidenceReviewDialog(kind, id, status = "") {
  const isConflict = kind === "conflict";
  const title = kind === "source" ? t("reviewSource") : kind === "claim" ? t("reviewClaim") : t("resolveConflict");
  const body = isConflict
    ? `<p>${t("conflictNote")}</p><div class="form-field"><label for="ledgerConflictAction">${t("resolveConflict")}</label><select id="ledgerConflictAction"><option value="KEEP_OPEN">${t("keepOpen")}</option><option value="WORKING_A">${t("workingA")}</option><option value="WORKING_B">${t("workingB")}</option><option value="INCOMPARABLE">${t("incomparable")}</option></select></div><div class="form-field"><label for="ledgerReviewReason">${t("rationale")}</label><textarea id="ledgerReviewReason" rows="4" maxlength="1000" required></textarea></div>`
    : `<p>${kind === "source" ? t("sourceReviewNote") : t("claimReviewNote")}</p><div class="form-field"><label for="ledgerReviewReason">${t("rationale")}</label><textarea id="ledgerReviewReason" rows="4" maxlength="1000" required placeholder="${t("reviewReasonPlaceholder")}"></textarea></div>`;
  showDialog(title, body,
    `<button type="button" class="btn btn-secondary" data-action="cancel-dialog">${escapeHtml(t("cancel"))}</button><button type="button" class="btn btn-primary" data-action="confirm-ledger-review">${escapeHtml(t("confirm"))}</button>`,
    "evidence-ledger-review");
  state.pendingAction = { kind, id, status };
}

async function performEvidenceReview() {
  const pending = state.pendingAction || {};
  const reason = $("#ledgerReviewReason")?.value?.trim() || "";
  if (reason.length < 8) { toast(t("reviewReasonRequired"), "error"); return; }
  try {
    if (pending.kind === "source") {
      await api.reviewEvidenceSource(pending.id, pending.status, reason);
      toast(t("sourceReviewSaved"));
    } else if (pending.kind === "claim") {
      await api.reviewClaim(pending.id, pending.status, reason);
      toast(t("claimReviewSaved"));
    } else if (pending.kind === "conflict") {
      const action = $("#ledgerConflictAction")?.value || "KEEP_OPEN";
      await api.resolveClaimConflict(pending.id, action, reason);
      toast(t("conflictSaved"));
    }
    closeDialog(); state.pendingAction = null; await refreshData(); navigate("evidence");
  } catch (error) { toast(error.message, "error"); }
}

async function submitEvidenceForm(form) {
  const mode = form.dataset.ledgerForm;
  try {
    if (mode === "source") {
      await api.createEvidenceSource({
        title: $("#ledgerSourceTitle")?.value?.trim() || "",
        source_type: $("#ledgerSourceType")?.value || "OPERATOR_NOTE",
        evidence_class: $("#ledgerEvidenceClass")?.value || "USER_PROVIDED",
        reference: $("#ledgerSourceReference")?.value?.trim() || "",
        content: $("#ledgerSourceSnapshot")?.value || "",
      });
      toast(t("sourceAdded"));
    } else if (mode === "claim") {
      const sourceIds = [...($("#ledgerClaimSources")?.selectedOptions || [])].map((option) => option.value);
      await api.createClaim({
        subject: $("#ledgerClaimSubject")?.value?.trim() || "",
        predicate: $("#ledgerClaimPredicate")?.value?.trim() || "",
        value: $("#ledgerClaimValue")?.value?.trim() || "",
        unit: $("#ledgerClaimUnit")?.value?.trim() || "",
        context: $("#ledgerClaimContext")?.value?.trim() || "",
        source_ids: sourceIds,
      });
      toast(t("claimAdded"));
    }
    await refreshData(); navigate("evidence");
  } catch (error) { toast(error.message, "error"); }
}

async function handleAction(action, id = "", target = null) {
  switch (action) {
    case "go-assets": navigate("assets"); return;
    case "go-missions": navigate("missions"); return;
    case "go-activity": navigate("activity"); return;
    case "ingest-guide": openSensorIngressGuide(); return;
    case "review-evidence-source": openEvidenceReviewDialog("source", id, target?.dataset.reviewStatus || "HUMAN_REVIEWED"); return;
    case "review-claim": openEvidenceReviewDialog("claim", id, target?.dataset.reviewStatus || "REVIEWED_SUPPORTED"); return;
    case "resolve-claim-conflict": openEvidenceReviewDialog("conflict", id); return;
    case "confirm-ledger-review": await performEvidenceReview(); return;
    case "filter-observations": state.observationsFilter = target?.dataset.filter || "all"; renderCurrentPage(); return;
    case "new-reading": {
      try { await api.simulateObservation(); toast(t("observationCreated")); await refreshData(); navigate("observations"); }
      catch (error) { toast(error.message, "error"); }
      return;
    }
    case "register-asset": openAssetDialog(); return;
    case "create-user": if (state.user?.role === "SUPERVISOR") openUserDialog(); else toast(t("authSupervisorRequired"), "error"); return;
    case "change-own-password": if (state.user) openOwnPasswordDialog(); return;
    case "deactivate-user": {
      if (state.user?.role !== "SUPERVISOR" || !id) { toast(t("authSupervisorRequired"), "error"); return; }
      try { await api.deactivateUser(id); state.users = await api.users(); renderCurrentPage(); toast(t("authUserDeactivated")); }
      catch (error) { toast(error.message, "error"); }
      return;
    }
    case "reset-user-password": {
      if (state.user?.role !== "SUPERVISOR" || !id) { toast(t("authSupervisorRequired"), "error"); return; }
      openUserPasswordDialog(id); return;
    }
    case "register-robot-adapter": openRobotAdapterDialog(); return;
    case "register-agent-candidate": openAgentCandidateDialog(); return;
    case "enable-dispatch-inhibit": openSafetyInhibitDialog(true); return;
    case "release-dispatch-inhibit": openSafetyInhibitDialog(false); return;
    case "confirm-safety-inhibit": await performSafetyInhibit(); return;
    case "sweep-expired": {
      try {
        const result = await api.sweepExpiredCommands();
        await refreshData();
        toast(result.expired_count ? t("executionDeadlinesExpired", { count: result.expired_count }) : t("noExecutionDeadlinesExpired"), result.expired_count ? "error" : "success");
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "run-adapter-conformance": {
      try {
        const result = await api.runRobotConformance(id);
        await refreshData();
        toast(`${t("conformanceFinished")}: ${result.checks_passed}/${result.checks_total} · ${t(result.status === "PASS" ? "conformancePassed" : "conformanceFailed")}`,
          result.status === "PASS" ? "success" : "error");
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "create-robot-integration": openRobotIntegrationDialog(id); return;
    case "assess-robot-integration": openRobotAssessmentDialog(id); return;
    case "review-robot-integration": openRobotReviewDialog(id); return;
    case "approve-robot-integration": await performRobotReview(id, "APPROVE"); return;
    case "reject-robot-integration": await performRobotReview(id, "REJECT"); return;
    case "run-agent": {
      try {
        const result = await api.runAgent(id);
        if (result.created) toast(t("agentProposalCreated"));
        else if (result.existing) toast(t("existingProposal"));
        else toast(t("noTrigger"), "error");
        await refreshData();
        if (result.mission?.id) navigate("missions");
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "run-team": {
      try {
        const result = await api.runAgent(id);
        await refreshData();
        if (result.orchestration?.id) {
          state.selectedAgentRun = result.orchestration;
          renderCurrentPage();
        }
        if (result.created) toast(t("agentTeamRunCreated"));
        else if (result.existing) toast(t("agentTeamRunExisting"));
        else toast(t("agentTeamRunCompleted"));
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "new-agent-chat": await createAgentChat(); return;
    case "delete-agent-chat": await deleteAgentChat(id); return;
    case "select-agent-chat": await selectAgentChat(id); return;
    case "send-agent-chat": await sendAgentChat(); return;
    case "run-agent-team-chat": await runAgentTeamFromChat(); return;
    case "save-agent-message-memory": await saveAgentMessageToMemory(id); return;
    case "delete-agent-memory": await deleteAgentMemory(id); return;
    case "remove-chat-attachment": await removeChatDraftAttachment(id); return;
    case "chat-attach": $("#agentChatFileInput")?.click(); return;
    case "chat-camera": $("#agentChatCameraInput")?.click(); return;
    case "chat-record": await toggleChatRecording(); return;
    case "chat-dictate": startChatDictation(); return;
    case "chat-transcribe": await transcribeChatAttachment(id); return;
    case "speak-agent-message": speakAgentMessage(id); return;
    case "chat-suggestion": {
      state.agentChatDraft = target?.dataset.prompt || "";
      renderCurrentPage();
      $("#agentChatComposer")?.focus();
      return;
    }
    case "view-agent-run": {
      try {
        state.selectedAgentRun = await api.agentOrchestrationRun(id);
        renderCurrentPage();
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "probe-nexus": {
      try {
        const result = await api.probeNexus();
        await refreshData();
        toast(`${t("nexusProbeSuccess")} · ${result.runtime_mode || "unknown"} · ${t("nexusProbeNotInference")}`, "success");
      } catch (error) {
        await refreshData();
        toast(`${t("nexusProbeFailure")}: ${error.message}`, "error");
      }
      return;
    }
    case "test-external-agent": {
      try {
        state.agentTestResult = await api.testExternalAgent(id, target?.dataset.observationId || "");
        renderCurrentPage();
        toast(t("externalAgentTestFinished"));
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "mission-detail": await openMissionDetail(id); return;
    case "reconcile-mission": openReconciliationDialog(id); return;
    case "open-reconciliation": { const missionId = id || state.pendingAction?.missionId; closeDialog(); openReconciliationDialog(missionId); return; }
    case "approve-mission": openDecisionDialog("approve", id); return;
    case "reject-mission": openDecisionDialog("reject", id); return;
    case "dispatch-mission": openDispatchDialog(id); return;
    case "confirm-decision": await performDecision(); return;
    case "confirm-dispatch": await performDispatch(); return;
    case "advance-simulator": await performSimulatorAdvance(id, target?.dataset.missionId || "", target?.dataset.sequenceNo || ""); return;
    case "confirm-reconciliation": await performReconciliation(); return;
    case "cancel-dialog": closeDialog(); return;
    case "filter-missions": state.missionsFilter = target?.dataset.filter || "all"; renderCurrentPage(); return;
    case "model-advice": {
      try {
        const result = await api.modelAdvice(id);
        state.modelSummary = result;
        toast(t("modelSummaryReady"));
        navigate("models");
      } catch (error) { toast(error.message, "error"); }
      return;
    }
    case "model-probe": await probeModelProvider("", "default"); return;
    case "model-provider-discover": await discoverModels(target?.dataset.provider || id); return;
    case "save-provider-credential": await saveProviderCredential(); return;
    case "activate-model-provider": await activateModelProvider(); return;
    case "navigate-agent-chat": navigate("agents"); return;
    case "remove-provider-credential": await removeProviderCredential(target?.dataset.provider || id); return;
    case "choose-provider-credential": chooseProviderCredential(target?.dataset.provider || id); return;
    case "open-model-gateway": navigate("models"); return;
    case "model-provider-probe": await probeModelProvider(target?.dataset.provider || id, "default"); return;
    case "model-route-generation-test": await testModelGeneration(target?.dataset.scope || "default"); return;
    case "save-model-route": await saveModelRoute(target?.dataset.scope || "default"); return;
    case "save-agent-model-route": await saveAgentModelRoute(target?.dataset.role || ""); return;
    case "reset-agent-model-route": await resetAgentModelRoute(target?.dataset.role || ""); return;
    case "model-refresh-usage": {
      try { state.modelUsage = await api.modelUsage(); renderCurrentPage(); toast(t("modelUsageRefreshed")); }
      catch (error) { toast(error.message, "error"); }
      return;
    }
    case "refresh": {
      try { await refreshData(); toast(t("actionSuccess")); }
      catch (error) { toast(error.message, "error"); }
      return;
    }
    case "reload": await loadWorkspace(); return;
    default: return;
  }
}

function closeSidebar() {
  $("#sidebar").classList.remove("is-open");
  $("#sidebarScrim").classList.remove("is-visible");
}

function openSidebar() {
  $("#sidebar").classList.add("is-open");
  $("#sidebarScrim").classList.add("is-visible");
}

function bindEvents() {
  // Navigation lives in several sidebar groups (Workspace, Intelligence and
  // System); bind once at the common sidebar container.
  bindSidebarNavigation($("#sidebar"), navigate);

  $("#pageRoot").addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (target) handleAction(target.dataset.action, target.dataset.id || "", target);
  });

  $("#pageRoot").addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-ledger-form]");
    if (!form) return;
    event.preventDefault();
    await submitEvidenceForm(form);
  });

  $("#pageRoot").addEventListener("input", (event) => {
    if (event.target?.id === "observationSearch") applyObservationSearchFilter();
    if (event.target?.id === "agentChatComposer") state.agentChatDraft = event.target.value;
    if (event.target?.id === "modelActivationModel") { state.modelActivationDraft = { ...(state.modelActivationDraft || {}), model_id: event.target.value }; }
    if (event.target?.dataset.routeModel) {
      const scope = event.target.dataset.routeModel;
      state.modelRouteDrafts[scope] = { ...(state.modelRouteDrafts[scope] || {}), model_id: event.target.value };
    }
    if (event.target?.dataset.agentRouteModel) {
      const roleKey = event.target.dataset.agentRouteModel;
      state.modelAgentRouteDrafts[roleKey] = { ...(state.modelAgentRouteDrafts[roleKey] || {}), model_id: event.target.value };
    }
  });
  $("#pageRoot").addEventListener("change", async (event) => {
    if (event.target?.id === "agentChatFileInput" || event.target?.id === "agentChatCameraInput") {
      await uploadAgentChatFiles(event.target.files || []);
      event.target.value = "";
    }
    if (event.target?.id === "agentChatAgentSelect") await changeChatAgent(event.target.value);
    if (event.target?.id === "modelActivationProvider") {
      const providerId = event.target.value;
      const provider = state.modelProviderCatalog?.providers?.find((item) => item.id === providerId);
      state.modelActivationDraft = { provider_id: providerId, model_id: provider?.default_model || "" };
      renderCurrentPage();
    }
    if (event.target?.id === "modelCredentialProvider") {
      state.modelCredentialProvider = event.target.value;
      renderCurrentPage();
    }
    if (event.target?.dataset.routeProvider) {
      const scope = event.target.dataset.routeProvider;
      const providerId = event.target.value;
      const provider = state.modelProviderCatalog?.providers?.find((item) => item.id === providerId);
      state.modelRouteDrafts[scope] = { provider_id: providerId, model_id: provider?.default_model || "" };
      renderCurrentPage();
    }
    if (event.target?.dataset.agentRouteProvider) {
      const roleKey = event.target.dataset.agentRouteProvider;
      const providerId = event.target.value;
      const provider = state.modelProviderCatalog?.providers?.find((item) => item.id === providerId);
      state.modelAgentRouteDrafts[roleKey] = { provider_id: providerId, model_id: provider?.default_model || "" };
      renderCurrentPage();
    }
  });
  $("#pageRoot").addEventListener("keydown", (event) => {
    if (event.target?.id === "agentChatComposer" && event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault(); sendAgentChat();
    }
  });
  $("#pageRoot").addEventListener("paste", (event) => {
    if (!$("#agentChatDrop")?.contains(event.target)) return;
    const files = [...(event.clipboardData?.items || [])].filter((item) => item.kind === "file").map((item) => item.getAsFile()).filter(Boolean);
    if (files.length) { event.preventDefault(); uploadAgentChatFiles(files); }
  });
  $("#pageRoot").addEventListener("dragover", (event) => {
    if ($("#agentChatDrop")?.contains(event.target)) { event.preventDefault(); $("#agentChatDrop").classList.add("is-dragging"); }
  });
  $("#pageRoot").addEventListener("dragleave", (event) => {
    if (!$("#agentChatDrop")?.contains(event.relatedTarget)) $("#agentChatDrop")?.classList.remove("is-dragging");
  });
  $("#pageRoot").addEventListener("drop", (event) => {
    if (!$("#agentChatDrop")?.contains(event.target)) return;
    event.preventDefault(); $("#agentChatDrop").classList.remove("is-dragging");
    uploadAgentChatFiles(event.dataTransfer?.files || []);
  });

  $("#dialogForm").addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    if (target.dataset.action === "cancel-dialog") {
      event.preventDefault();
      closeDialog();
    } else if (target.dataset.action === "advance-simulator") {
      event.preventDefault();
      handleAction(target.dataset.action, target.dataset.id || "", target);
    }
  });

  $("#dialogActions").addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (target) handleAction(target.dataset.action, target.dataset.id || "", target);
  });

  $("#dialogForm").addEventListener("submit", async (event) => {
    if (!state.dialogMode) return;
    event.preventDefault();
    try {
      if (state.dialogMode === "change-own-password") {
        const current_password = $("#currentOwnPassword")?.value || "";
        const new_password = $("#newOwnPassword")?.value || "";
        const confirm_password = $("#confirmOwnPassword")?.value || "";
        if (new_password !== confirm_password) { toast(t("authPasswordMismatch"), "error"); return; }
        await api.changePassword({ current_password, new_password });
        closeDialog(); state.user = null; toast(t("authPasswordChangedLogin")); renderAuthGate("login");
      } else if (state.dialogMode === "reset-user-password") {
        const password = $("#resetUserPassword")?.value || "";
        await api.resetUserPassword(state.pendingAction?.userId, password);
        closeDialog(); toast(t("authPasswordReset"));
      } else if (state.dialogMode === "create-user") {
        const username = $("#newUserUsername")?.value?.trim() || "";
        const password = $("#newUserPassword")?.value || "";
        const role = $("#newUserRole")?.value || "OPERATOR";
        const display_name = $("#newUserDisplayName")?.value?.trim() || username;
        await api.createUser({ username, password, role, display_name });
        closeDialog(); state.users = await api.users(); renderCurrentPage(); toast(t("authUserCreated"));
      } else if (state.dialogMode === "register-asset") {
        const name = $("#assetNameInput")?.value?.trim() || "";
        const asset_type = $("#assetTypeInput")?.value || "other";
        const location = $("#assetLocationInput")?.value?.trim() || "";
        if (!name) { toast(t("nameRequired"), "error"); return; }
        await api.createAsset({ name, asset_type, location });
        closeDialog(); toast(t("assetCreated")); await refreshData();
      } else if (state.dialogMode === "register-robot-adapter") {
        const body = {
          name: $("#robotAdapterName")?.value?.trim() || "",
          protocol_family: $("#robotProtocol")?.value || "CUSTOM",
          adapter_version: $("#robotAdapterVersion")?.value?.trim() || "",
          vendor: $("#robotAdapterVendor")?.value?.trim() || "",
          support_status: $("#robotAdapterSupport")?.value || "UNASSESSED",
          documentation_ref: $("#robotAdapterDocs")?.value?.trim() || "",
          declared_capabilities: ($("#robotAdapterCapabilities")?.value || "").split(",").map((value) => value.trim()).filter(Boolean),
        };
        await api.registerRobotAdapter(body);
        closeDialog(); toast(t("adapterRegistered")); await refreshData(); navigate("robot-connect");
      } else if (state.dialogMode === "create-robot-integration") {
        await api.createRobotIntegration({
          asset_id: $("#robotAssetSelect")?.value || "",
          adapter_id: state.pendingAction?.adapterId || "",
          notes: $("#robotIntegrationNotes")?.value?.trim() || "",
        });
        closeDialog(); toast(t("integrationCreated")); await refreshData(); navigate("robot-connect");
      } else if (state.dialogMode === "register-agent-candidate") {
        const body = {
          name: $("#agentCandidateName")?.value?.trim() || "",
          provider: $("#agentCandidateProvider")?.value?.trim() || "",
          version: $("#agentCandidateVersion")?.value?.trim() || "",
          transport: $("#agentCandidateTransport")?.value || "A2A",
          documentation_ref: $("#agentCandidateDocs")?.value?.trim() || "",
          declared_capabilities: ($( "#agentCandidateCapabilities")?.value || "").split(",").map((value) => value.trim()).filter(Boolean),
          requested_permissions: ($( "#agentCandidatePermissions")?.value || "").split(",").map((value) => value.trim()).filter(Boolean),
        };
        await api.registerAgentCandidate(body);
        closeDialog(); toast(t("agentCandidateRegistered")); await refreshData(); navigate("agents");
      } else if (state.dialogMode === "assess-robot-integration") {
        const checks = $$(".robot-check-row", $("#dialogBody")).map((row) => ({
          check_key: row.dataset.checkKey,
          status: $("[data-check-status]", row)?.value || "NOT_ASSESSED",
          evidence_class: $("[data-check-evidence]", row)?.value || "NONE",
          evidence_ref: $("[data-check-ref]", row)?.value?.trim() || "",
          notes: $("[data-check-notes]", row)?.value?.trim() || "",
        }));
        await api.updateRobotChecks(state.pendingAction?.integrationId, checks);
        closeDialog(); toast(t("assessmentSaved")); await refreshData();
      }
    } catch (error) { toast(error.message, "error"); }
  });

  $("#languageSelect").addEventListener("change", (event) => {
    setLanguage(event.target.value);
    applyTranslations();
    renderCurrentPage();
    toast(t("languageSaved"));
    if ($( "#appDialog").open) closeDialog();
  });

  $("#mobileMenu").addEventListener("click", openSidebar);
  $("#sidebarScrim").addEventListener("click", closeSidebar);
  window.addEventListener("hashchange", () => navigate(location.hash.replace(/^#\/?/, "") || "overview"));
  window.addEventListener("resize", () => { if (window.innerWidth > 820) closeSidebar(); });
}

function renderAuthGate(mode, errorMessage = "") {
  const setup = mode === "setup";
  $("#appShell").hidden = true;
  $("#authGate").hidden = false;
  $("#authGateTitle").textContent = t(setup ? "authSetupTitle" : "authLoginTitle");
  $("#authGateIntro").textContent = t(setup ? "authSetupIntro" : "authLoginIntro");
  const lang = `<div class="auth-gate-language"><select id="authLanguageSelect" aria-label="Language"><option value="en">English</option><option value="zh-CN">简体中文</option><option value="ar">العربية</option></select></div>`;
  const fields = setup ? `
    <label>${t("authDisplayName")}<input name="display_name" maxlength="80" autocomplete="name"></label>
    <label>${t("authUsername")}<input name="username" minlength="3" maxlength="48" autocomplete="username" required></label>
    <label>${t("authPassword")}<input name="password" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></label>
    <label>${t("authConfirmPassword")}<input name="confirm_password" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></label>` : `
    <label>${t("authUsername")}<input name="username" autocomplete="username" required></label>
    <label>${t("authPassword")}<input name="password" type="password" autocomplete="current-password" required></label>`;
  const help = setup ? `<div class="auth-gate-token-note">${t("authSetupHelp")}<br>${t("authPasswordPolicy")}</div>` : "";
  const demoAction = state.demoModeAvailable ? `<div class="auth-demo-separator"><span>${t("authDemoIntro")}</span><button class="btn btn-secondary auth-demo-button" id="demoContinueButton" type="button">${t("authContinueDemo")}</button></div>` : "";
  // Make permanent local account creation/sign-in the primary path; keep DEMO as a secondary option.
  $("#authGateContent").innerHTML = `${lang}<form class="auth-gate-form" id="authForm" data-mode="${setup ? "setup" : "login"}">${fields}<div class="auth-gate-error" id="authError" role="alert">${escapeHtml(errorMessage)}</div><button class="btn btn-moss" type="submit">${t(setup ? "authCreateSupervisor" : "authSignIn")}</button></form>${help}${demoAction}`;
  $("#authLanguageSelect").value = getLanguage();
  $("#authLanguageSelect").addEventListener("change", (event) => {
    setLanguage(event.target.value); applyTranslations(); renderAuthGate(mode, errorMessage);
  });
  $("#demoContinueButton")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api.authDemo();
      const me = await api.authMe();
      toast(t("demoSessionStarted"));
      await enterWorkspace(me.user);
    } catch (error) {
      const authError = $("#authError");
      if (authError) authError.textContent = error.message || t("actionFailed");
      button.disabled = false;
    }
  });
  $("#authGate").dir = getLanguage() === "ar" ? "rtl" : "ltr";
}

async function enterWorkspace(user) {
  state.user = user;
  $("#authGate").hidden = true;
  $("#appShell").hidden = false;
  $("#sessionDisplayName").textContent = user.display_name || user.username;
  const roleKey = user.role === "SUPERVISOR" ? "authRoleSupervisor" : user.role === "DEMO" ? "demoGuestRole" : "authRoleOperator";
  $("#sessionRole").textContent = t(roleKey);
  $("#sessionAvatar").textContent = user.role === "DEMO" ? "DE" : (user.display_name || user.username).slice(0, 2).toUpperCase();
  document.body.dataset.role = user.role;
  const demoBanner = $("#demoModeBanner");
  if (demoBanner) {
    demoBanner.hidden = user.role !== "DEMO";
    demoBanner.textContent = user.role === "DEMO" ? t("demoModeNotice") : "";
  }
  await loadWorkspace();
}

async function handleAuthSubmit(event) {
  event.preventDefault();
  const form = event.target;
  const data = new FormData(form);
  const mode = form.dataset.mode;
  const payload = Object.fromEntries(data.entries());
  const error = $("#authError");
  const button = $("button[type=submit]", form);
  button.disabled = true;
  error.textContent = "";
  try {
    if (mode === "setup") {
      if (payload.password !== payload.confirm_password) throw new Error(t("authPasswordMismatch"));
      delete payload.confirm_password;
      await api.authBootstrap(payload);
      toast(t("authAccountCreated"));
    } else {
      await api.authLogin(payload);
    }
    const me = await api.authMe();
    await enterWorkspace(me.user);
  } catch (err) {
    error.textContent = err.message || t("actionFailed");
    button.disabled = false;
  }
}

async function boot() {
  let storedLanguage = "en";
  try { storedLanguage = localStorage.getItem("farmweave-language") || "en"; } catch { /* no storage */ }
  setLanguage(storedLanguage);
  $("#languageSelect").value = getLanguage();
  applyTranslations();
  bindEvents();
  $("#authGate").addEventListener("submit", handleAuthSubmit);
  $("#logoutButton").addEventListener("click", async () => {
    try { await api.authLogout(); } catch { /* local session may already be expired */ }
    state.user = null; state.users = [];
    try {
      const status = await api.authStatus();
      state.demoModeAvailable = !!status.demo_mode_available;
      renderAuthGate(status.setup_required ? "setup" : "login");
    } catch { renderAuthGate("login"); }
  });
  try {
    const status = await api.authStatus();
    state.demoModeAvailable = !!status.demo_mode_available;
    if (status.authenticated) await enterWorkspace(status.user);
    else if (status.setup_required) renderAuthGate("setup");
    else renderAuthGate("login");
  } catch (error) {
    renderAuthGate("login", error.message || t("apiDisconnected"));
  }
  window.setInterval(() => {
    if (state.user && document.visibilityState === "visible" && !$("#appDialog").open) {
      refreshData().catch((error) => { if (error.status !== 401) setApiState(false); });
    }
  }, 45000);
}

boot();
