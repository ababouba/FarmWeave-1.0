const REQUEST_TIMEOUT_MS = 12000;

export async function apiRequest(path, options = {}) {
  const controller = new AbortController();
  const timeoutMs = Math.max(1000, Math.min(Number(options.timeoutMs) || REQUEST_TIMEOUT_MS, 120000));
  const { timeoutMs: _ignoredTimeoutMs, ...fetchOptions } = options;
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
  const headers = new Headers(options.headers || {});
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  const method = String(options.method || "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("fw_csrf="))?.slice("fw_csrf=".length) || "";
    if (csrf) headers.set("X-CSRF-Token", decodeURIComponent(csrf));
  }

  try {
    const response = await fetch(path, {
      ...fetchOptions,
      headers,
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload?.ok) {
      const message = payload?.error?.message || `Request failed (${response.status})`;
      const error = new Error(message);
      error.status = response.status;
      error.code = payload?.error?.code || "request_failed";
      throw error;
    }
    return payload.data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The request timed out. Check that the local server is running.");
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

export async function apiUpload(path, file) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 60000);
  const csrf = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("fw_csrf="))?.slice("fw_csrf=".length) || "";
  const headers = new Headers({ "Content-Type": file.type || "application/octet-stream", "X-File-Name": encodeURIComponent(file.name || "recording") });
  if (csrf) headers.set("X-CSRF-Token", decodeURIComponent(csrf));
  try {
    const response = await fetch(path, { method: "POST", body: file, headers, credentials: "same-origin", cache: "no-store", signal: controller.signal });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload?.ok) {
      const error = new Error(payload?.error?.message || `Upload failed (${response.status})`);
      error.status = response.status; error.code = payload?.error?.code || "upload_failed";
      throw error;
    }
    return payload.data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The attachment upload timed out.");
    throw error;
  } finally { window.clearTimeout(timeoutId); }
}

export const api = {
  authStatus: () => apiRequest("/api/auth/status"),
  authMe: () => apiRequest("/api/auth/me"),
  authBootstrap: (body) => apiRequest("/api/auth/bootstrap", { method: "POST", body }),
  authLogin: (body) => apiRequest("/api/auth/login", { method: "POST", body }),
  authDemo: () => apiRequest("/api/auth/demo", { method: "POST", body: {} }),
  authLogout: () => apiRequest("/api/auth/logout", { method: "POST", body: {} }),
  changePassword: (body) => apiRequest("/api/auth/change-password", { method: "POST", body }),
  users: () => apiRequest("/api/users"),
  createUser: (body) => apiRequest("/api/users", { method: "POST", body }),
  deactivateUser: (id) => apiRequest(`/api/users/${encodeURIComponent(id)}/deactivate`, { method: "POST", body: {} }),
  resetUserPassword: (id, password) => apiRequest(`/api/users/${encodeURIComponent(id)}/password`, { method: "POST", body: { password } }),
  health: () => apiRequest("/api/health"),
  overview: () => apiRequest("/api/overview"),
  settings: () => apiRequest("/api/settings"),
  safetyStatus: () => apiRequest("/api/safety/status"),
  setDispatchInhibit: (enabled, reason) => apiRequest("/api/safety/dispatch-inhibit", { method: "POST", body: { enabled, reason } }),
  assets: () => apiRequest("/api/assets"),
  createAsset: (body) => apiRequest("/api/assets", { method: "POST", body }),
  robotConnect: () => apiRequest("/api/robot-connect"),
  robotDeviceStatus: () => apiRequest("/api/robot-connect/device-status"),
  postRobotHeartbeat: (body) => apiRequest("/api/robot-connect/heartbeats", { method: "POST", body }),
  robotConformanceRuns: (limit = 10) => apiRequest(`/api/robot-connect/conformance?limit=${encodeURIComponent(limit)}`),
  runRobotConformance: (adapter_id) => apiRequest("/api/robot-connect/conformance/run", { method: "POST", body: { adapter_id } }),
  registerRobotAdapter: (body) => apiRequest("/api/robot-connect/adapters", { method: "POST", body }),
  createRobotIntegration: (body) => apiRequest("/api/robot-connect/integrations", { method: "POST", body }),
  updateRobotChecks: (id, checks) => apiRequest(`/api/robot-connect/integrations/${encodeURIComponent(id)}/checks`, { method: "POST", body: { checks } }),
  reviewRobotIntegration: (id, decision, reason, reviewed_by = "local_operator") => apiRequest(`/api/robot-connect/integrations/${encodeURIComponent(id)}/review`, { method: "POST", body: { decision, reason, reviewed_by } }),
  observations: () => apiRequest("/api/observations"),
  simulateObservation: () => apiRequest("/api/observations/simulate", { method: "POST", body: {} }),
  agents: () => apiRequest("/api/agents"),
  agentOrchestration: () => apiRequest("/api/agent-orchestration"),
  probeNexus: () => apiRequest("/api/nexus/probe", { method: "POST", body: {} }),
  agentOrchestrationRuns: (limit = 10) => apiRequest(`/api/agent-orchestration/runs?limit=${encodeURIComponent(limit)}`),
  agentOrchestrationRun: (id) => apiRequest(`/api/agent-orchestration/runs/${encodeURIComponent(id)}`),
  agentChatProfiles: () => apiRequest("/api/agent-chat/profiles"),
  agentChatConversations: () => apiRequest("/api/agent-chat/conversations"),
  agentChatMemory: () => apiRequest("/api/agent-chat/memory"),
  saveAgentMemory: (body) => apiRequest("/api/agent-chat/memory", { method: "POST", body }),
  deleteAgentMemory: (id) => apiRequest(`/api/agent-chat/memory/${encodeURIComponent(id)}`, { method: "DELETE", body: {} }),
  previewAgentTeamPlan: (id) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}/team-plan`, { method: "POST", body: {} }),
  runAgentTeamReview: (id) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}/team-run`, { method: "POST", body: {}, timeoutMs: 240000 }),
  createAgentChatConversation: (agent_key = "team") => apiRequest("/api/agent-chat/conversations", { method: "POST", body: { agent_key } }),
  agentChatConversation: (id) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}`),
  deleteAgentChatConversation: (id) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  updateAgentChatAgent: (id, agent_key) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}`, { method: "PATCH", body: { agent_key } }),
  uploadAgentAttachment: (conversationId, file) => apiUpload(`/api/agent-chat/conversations/${encodeURIComponent(conversationId)}/attachments`, file),
  sendAgentChatMessage: (id, content, attachment_ids = []) => apiRequest(`/api/agent-chat/conversations/${encodeURIComponent(id)}/messages`, { method: "POST", body: { content, attachment_ids }, timeoutMs: 90000 }),
  transcribeAgentAttachment: (id) => apiRequest(`/api/agent-chat/attachments/${encodeURIComponent(id)}/transcribe`, { method: "POST", body: {}, timeoutMs: 60000 }),
  discardAgentAttachment: (id) => apiRequest(`/api/agent-chat/attachments/${encodeURIComponent(id)}/discard`, { method: "DELETE" }),
  registerAgentCandidate: (body) => apiRequest("/api/agent-connect/candidates", { method: "POST", body }),
  testExternalAgent: (candidateId, observation_id) => apiRequest(`/api/agent-connect/candidates/${encodeURIComponent(candidateId)}/test`, { method: "POST", body: { observation_id } }),
  capabilities: () => apiRequest("/api/capabilities"),
  runAgent: (observation_id) => apiRequest("/api/agents/run", { method: "POST", body: { observation_id }, timeoutMs: 60000 }),
  sweepExpiredCommands: (now) => apiRequest("/api/runtime/maintenance/sweep-expired", { method: "POST", body: now ? { now } : {} }),
  maintenanceRuns: (limit = 8) => apiRequest(`/api/runtime/maintenance/runs?limit=${encodeURIComponent(limit)}`),
  missions: () => apiRequest("/api/missions"),
  mission: (id) => apiRequest(`/api/missions/${encodeURIComponent(id)}`),
  missionPreflight: (id) => apiRequest(`/api/missions/${encodeURIComponent(id)}/preflight`),
  approveMission: (id, reason) => apiRequest(`/api/missions/${encodeURIComponent(id)}/approve`, { method: "POST", body: { reason } }),
  rejectMission: (id, reason) => apiRequest(`/api/missions/${encodeURIComponent(id)}/reject`, { method: "POST", body: { reason } }),
  dispatchMission: (id) => apiRequest(`/api/missions/${encodeURIComponent(id)}/dispatch`, { method: "POST", body: {} }),
  advanceSimulator: (commandId, sequenceNo) => apiRequest(`/api/robot-connect/commands/${encodeURIComponent(commandId)}/simulator/advance`, { method: "POST", body: { sequence_no: sequenceNo } }),
  reconcileMission: (id, body) => apiRequest(`/api/missions/${encodeURIComponent(id)}/reconcile`, { method: "POST", body }),
  audit: () => apiRequest("/api/audit"),
  evidenceLedger: () => apiRequest("/api/evidence-ledger"),
  createEvidenceSource: (body) => apiRequest("/api/evidence-ledger/sources", { method: "POST", body }),
  createClaim: (body) => apiRequest("/api/evidence-ledger/claims", { method: "POST", body }),
  reviewEvidenceSource: (id, status, reason) => apiRequest(`/api/evidence-ledger/sources/${encodeURIComponent(id)}/review`, { method: "POST", body: { status, reason } }),
  reviewClaim: (id, status, reason) => apiRequest(`/api/evidence-ledger/claims/${encodeURIComponent(id)}/review`, { method: "POST", body: { status, reason } }),
  resolveClaimConflict: (id, action, rationale) => apiRequest(`/api/evidence-ledger/conflicts/${encodeURIComponent(id)}/disposition`, { method: "POST", body: { action, rationale } }),
  modelStatus: (scope = "default") => apiRequest(`/api/models/status?scope=${encodeURIComponent(scope)}`),
  modelRuntimeSettings: () => apiRequest("/api/models/runtime-settings"),
  activateModelProvider: (provider_id, model_id, enable_agent_models) => apiRequest("/api/models/activate", { method: "POST", body: { provider_id, model_id, enable_agent_models }, timeoutMs: 90000 }),
  modelProviders: () => apiRequest("/api/models/providers"),
  saveProviderCredentials: (provider_id, api_key, base_url = "") => apiRequest("/api/models/providers/credentials", { method: "POST", body: { provider_id, api_key, base_url } }),
  removeProviderCredentials: (providerId) => apiRequest(`/api/models/providers/${encodeURIComponent(providerId)}/credentials`, { method: "DELETE", body: {} }),
  listProviderModels: (providerId) => apiRequest(`/api/models/providers/${encodeURIComponent(providerId)}/models`, { timeoutMs: 35000 }),
  probeModelProvider: (providerId = "", scope = "default") => apiRequest("/api/models/probe", { method: "POST", body: { provider_id: providerId || null, scope }, timeoutMs: 35000 }),
  testModelGeneration: (scope, provider_id, model_id) => apiRequest("/api/models/test-generation", { method: "POST", body: { scope, provider_id, model_id }, timeoutMs: 60000 }),
  selectModelRoute: (scope, provider_id, model_id) => apiRequest("/api/models/routes", { method: "POST", body: { scope, provider_id, model_id } }),
  modelAgentRoutes: () => apiRequest("/api/models/agent-routes"),
  selectModelAgentRoute: (role_key, provider_id, model_id) => apiRequest("/api/models/agent-routes", { method: "POST", body: { role_key, provider_id, model_id } }),
  resetModelAgentRoute: (role_key) => apiRequest(`/api/models/agent-routes/${encodeURIComponent(role_key)}`, { method: "DELETE", body: {} }),
  modelUsage: () => apiRequest("/api/models/usage"),
  modelAdvice: (observation_id) => apiRequest("/api/models/advice", { method: "POST", body: { observation_id } }),
};
