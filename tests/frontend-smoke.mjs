import test from 'node:test';
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { missionDialog, preflightDialog, reconciliationDialog, agentCandidateDialog, renderPage } from '../web/js/views.js';
import { setLanguage, t } from '../web/js/i18n.js';
import { bindSidebarNavigation, updateSidebarNavigation } from '../web/js/navigation.js';

const baseObservation = {
  id: 'OBS-TEST-001',
  source_id: 'bridge-field-a',
  asset_id: 'SENSOR-001',
  quantity: 'soil_moisture',
  value: 0.31,
  unit: 'm3/m3',
  observed_at: '2026-12-16T08:30:00Z',
  received_at: '2026-12-16T08:31:00Z',
  calibration_ref: null,
  quality_flags: [],
  provenance: {},
  schema_version: '1.0.0',
  freshness_seconds: 10,
};

test('external-reported observations cannot launch the demo agent from the UI', () => {
  const html = renderPage('observations', {
    observations: [{ ...baseObservation, evidence_class: 'EXTERNAL_REPORTED' }],
    observationsFilter: 'all',
  });
  assert.match(html, /disabled aria-disabled="true"/);
  assert.match(html, /EXTERNAL · UNVERIFIED/);
  assert.doesNotMatch(html, /data-action="run-agent"[^>]*>(Run inspection agent)<\/button>/);
});

test('simulated observations retain the demo inspection-agent action', () => {
  const html = renderPage('observations', {
    observations: [{ ...baseObservation, evidence_class: 'SIMULATED' }],
    observationsFilter: 'all',
  });
  assert.match(html, /data-action="run-agent"/);
  assert.doesNotMatch(html, /disabled aria-disabled="true"/);
});

test('empty evidence filter renders a no-match state, not a false no-data message', () => {
  const html = renderPage('observations', {
    observations: [{ ...baseObservation, evidence_class: 'SIMULATED' }],
    observationsFilter: 'EXTERNAL_REPORTED',
  });
  assert.match(html, /id="noObservationMatches" hidden/);
  assert.doesNotMatch(html, /No observations have been recorded\./);
});


test('Robot Connect page distinguishes a simulator from an unverified adapter candidate', () => {
  const html = renderPage('robot-connect', {
    robotConnect: {
      adapters: [
        { id: 'sim-1', name: 'Reference simulator', protocol_family: 'SIMULATOR', adapter_version: '0.1.0', support_status: 'INTERNAL_MAINTAINED', declared_capabilities: ['inspect_zone'], adapter_kind: 'BUILT_IN_SIMULATOR', lifecycle_status: 'SIMULATOR_ONLY' },
        { id: 'ros-1', name: 'ROS candidate', protocol_family: 'ROS2', adapter_version: '0.1.0', support_status: 'UNASSESSED', declared_capabilities: ['navigate'], adapter_kind: 'EXTERNAL_CANDIDATE', lifecycle_status: 'REGISTERED_UNVERIFIED' },
      ],
      integrations: [{ id: 'ri-1', asset_id: 'UGV-1', adapter_id: 'ros-1', lifecycle_status: 'MANUAL_ONLY', checks_passed: 0, check_count: 10, control_scope: 'NO_WRITE', asset: { name: 'Field UGV' }, adapter: { name: 'ROS candidate' }, checks: [] }],
      robot_assets: [{ id: 'UGV-1', name: 'Field UGV' }],
      summary: { adapters_total: 2, integration_records: 1, operator_reviewed: 0, physical_adapters: 1 },
    },
  });
  assert.match(html, /Reference simulator/);
  assert.match(html, /ROS candidate/);
  assert.match(html, /NO WRITE \/ NO PHYSICAL COMMANDS/);
  assert.match(html, /data-action="assess-robot-integration"/);
  assert.match(html, /Simulator evidence cannot qualify a physical adapter/);
  assert.match(html, /Only code-bundled adapters are loaded into the runtime/);
});

test('Robot Connect acceptance dialog renders all ten assessment fields', async () => {
  const { robotAssessmentDialog } = await import('../web/js/views.js');
  const keys = ['identity_firmware_confirmed','interface_legal_access_verified','capabilities_operating_domain_documented','read_write_permissions_established','data_semantics_documented','adapter_conformance_tests_passed','authentication_secrets_handled','failure_recovery_tested','safety_boundary_defined','real_integration_test_passed'];
  const html = robotAssessmentDialog({ asset_id: 'UGV-1', adapter_id: 'ros-1', checks: keys.map((check_key) => ({ check_key, status: 'NOT_ASSESSED', evidence_class: 'NONE', evidence_ref: '', notes: '' })) });
  assert.equal((html.match(/class="robot-check-row"/g) || []).length, 10);
  assert.match(html, /real-device integration test|real device integration test/i);
  assert.match(html, /Physical control is disabled|التحكم المادي معطّل|实体控制已禁用/);
  assert.doesNotMatch(html, /<option value=\"SIMULATED\"/);
});


test('UNKNOWN missions are visible in a dedicated reconciliation filter without a retry action', () => {
  const html = renderPage('missions', {
    missions: [{ id: 'mission-unknown-1', title: 'Uncertain inspection', status: 'UNKNOWN', asset_name: 'Reference UGV', updated_at: '2026-12-16T08:00:00Z' }],
    missionsFilter: 'unknown',
  });
  assert.match(html, /Needs reconciliation/);
  assert.match(html, /Uncertain inspection/);
  assert.doesNotMatch(html, /data-action="dispatch-mission"/);
});

test('UNKNOWN mission detail explicitly warns against blind redispatch', () => {
  const html = missionDialog({
    id: 'mission-unknown-1', status: 'UNKNOWN', title: 'Uncertain inspection', summary: 'Adapter outcome uncertain.',
    source_observation_id: 'OBS-1', tasks: [], events: [], decisions: [], commands: [], evidence: [], asset: null,
  });
  assert.match(html, /Outcome uncertain — reconciliation required/);
  assert.match(html, /Do not dispatch again until the adapter or device state is independently checked/);
});


test('UNKNOWN missions expose reconciliation but never redispatch', () => {
  const html = renderPage('missions', {
    missions: [{ id: 'mission-unknown-2', title: 'Unknown outcome', status: 'UNKNOWN', asset_name: 'Reference robot', updated_at: '2026-12-16T08:00:00Z' }],
    missionsFilter: 'all',
  });
  assert.match(html, /data-action="reconcile-mission"/);
  assert.doesNotMatch(html, /data-action="dispatch-mission"/);
});

test('manual reconciliation offers only block, fail or keep-unknown choices', () => {
  const html = reconciliationDialog();
  assert.match(html, /NOT_EXECUTED_CONFIRMED/);
  assert.match(html, /EXECUTION_FAILED_CONFIRMED/);
  assert.match(html, /KEEP_UNKNOWN/);
  assert.doesNotMatch(html, /COMPLETED|MARK_COMPLETE|RETRY/);
  assert.match(html, /not independently verified|غير متحقق منه بصورة مستقلة/);
});

test('operator reconciliation evidence is not rendered as simulator-confirmed', () => {
  const html = missionDialog({
    id: 'mission-blocked-1', status: 'BLOCKED', summary: 'Operator reviewed.',
    source_observation_id: 'OBS-2', tasks: [], events: [], decisions: [], commands: [],
    evidence: [{ evidence_type: 'OPERATOR_RECONCILIATION_REFERENCE', verification_status: 'OPERATOR_REPORTED_UNVERIFIED', evidence_class: 'EXTERNAL_REPORTED', source_id: 'local-log-7' }], asset: null,
  });
  assert.match(html, /Operator-reported reference · not independently verified/);
  assert.match(html, /local-log-7/);
  assert.doesNotMatch(html, /Simulator confirmed · not physical evidence/);
});


test('manual reconciliation strings are translated in English, Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['reconcileOutcome','reconciliationTitle','reconciliationAction','reconciliationNotExecuted','reconciliationFailed','reconciliationKeepUnknown','reconciliationEvidenceRef','reconciliationReason','reconciliationNoComplete','operatorReportedUnverified','recordReconciliation'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('safety page exposes persistent software dispatch inhibit and distinguishes physical E-stop', () => {
  const html = renderPage('safety', { safetyStatus: {
    dispatch_inhibited: true, state: 'INHIBITED', reason: 'Operator observed unsafe field conditions',
    updated_at: '2026-12-17T00:00:00Z', changed_by: 'local_operator', scope: 'LOCAL_SOFTWARE_DISPATCH_ONLY',
    physical_estop_available: false,
  } });
  assert.match(html, /New command reservations are inhibited/);
  assert.match(html, /release-dispatch-inhibit/);
  assert.match(html, /This software control cannot stop a moving robot/);
  assert.match(html, /LOCAL_SOFTWARE_DISPATCH_ONLY/);
});

test('safety controls are translated in English Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['navSafety','safetyTitle','enableDispatchInhibit','releaseDispatchInhibit','physicalEstopSeparate','inhibitReason'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('mission preflight shows every deterministic check and never claims physical control', () => {
  const checks = [
    'mission_ready','human_approval','dispatch_inhibit','observation_evidence','observation_freshness','skill_contract',
    'asset_readiness','asset_capability','runtime_adapter','adapter_asset_match','adapter_skill',
    'adapter_capability_contract','skill_catalog','runtime_health','execution_boundary',
  ].map((key) => ({ key, status: 'PASS', detail: 'internal test detail' }));
  const html = preflightDialog({ can_dispatch: true, status: 'PASS', scope: 'LOCAL_SIMULATOR_ONLY', physical_control_enabled: false, checks });
  assert.equal((html.match(/class="robot-check-row preflight-check-row"/g) || []).length, 15);
  assert.match(html, /Read-only preflight\. It does not send a command\./);
  assert.match(html, /Physical control is disabled/);
  assert.match(html, /internal test detail/);
});

test('blocked mission preflight displays a blocking state', () => {
  const html = preflightDialog({ can_dispatch: false, status: 'BLOCKED', scope: 'LOCAL_SIMULATOR_ONLY', checks: [{ key: 'observation_freshness', status: 'FAIL' }] });
  assert.match(html, /Dispatch is blocked/);
  assert.match(html, /Observation is fresh for this skill/);
});

test('preflight interface strings are translated in all three languages', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = [
    'preflightTitle','preflightReadOnly','preflightDispatchInhibit','preflightAllPassed','preflightBlocked','dispatchPreflightBlocked',
    'preflightMissionReady','preflightHumanApproval','preflightDispatchInhibit','preflightObservationEvidence','preflightObservationFreshness',
    'preflightSkillContract','preflightAssetReadiness','preflightAssetCapability','preflightRuntimeAdapter',
    'preflightAdapterAssetMatch','preflightAdapterSkill','preflightSkillCatalog','preflightAdapterCapabilityContract','preflightRuntimeHealth','preflightExecutionBoundary',
  ];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('capability and skill page shows versioned skill-to-runtime compatibility and simulator boundaries', () => {
  const html = renderPage('capabilities', {
    capabilities: {
      scope: 'LOCAL_SIMULATOR_ONLY', physical_control_enabled: false,
      capabilities: { definitions: [
        { capability_id: 'farmweave.simulation.visual_inspection', title: 'Visual inspection', version: '1.0.0', evidence_class: 'SIMULATED', execution_scope: 'LOCAL_SIMULATOR_ONLY', description: 'sim only' },
        { capability_id: 'farmweave.simulation.zone_navigation', title: 'Zone navigation', version: '1.0.0', evidence_class: 'SIMULATED', execution_scope: 'LOCAL_SIMULATOR_ONLY', description: 'sim only' },
      ] },
      skills: { definitions: [ { skill_id: 'inspect_zone', version: '1.0.0', title: 'Inspect zone', description: 'test', required_capabilities: ['farmweave.simulation.visual_inspection'], runtime_available: true, runtime_compatible_adapters: ['farmweave-reference-robot'] , execution_scope: 'LOCAL_SIMULATOR_ONLY' } ] },
      runtime_adapters: [ { adapter_id: 'farmweave-reference-robot', adapter_version: '0.1.0', execution_mode: 'SIMULATOR_ASYNC', capabilities: ['farmweave.simulation.visual_inspection'], runtime_status: 'REGISTERED_IN_PROCESS' } ],
    },
  });
  assert.match(html, /inspect_zone/);
  assert.match(html, /farmweave\.simulation\.visual_inspection/);
  assert.match(html, /SIMULATOR_ASYNC/);
  assert.match(html, /runtime_compatible|farmweave-reference-robot/);
});

test('agent page renders the persisted multi-agent specialist trace and advisory model warning', () => {
  const html = renderPage('agents', {
    agents: [
      { id: 'farmweave.agent.observation-quality', name: 'Observation Quality Agent', version: '1.0.0', provider: 'FarmWeave Native', mode: 'MULTI_AGENT', role: 'EVIDENCE_QUALITY', state: 'READY', permissions: ['read:observations'], authority: 'ADVISORY_ONLY', trust_status: 'BUILT_IN_CODE', connected: false, execution_enabled: false, description: 'Checks evidence quality.' },
    ],
    agentOrchestration: {
      orchestration_version: '1.0.0',
      policy: { model_provider: 'ollama', model_specialists_enabled_by_configuration: true },
      latest_run: {
        status: 'COMPLETED', decision: 'WAITING_FOR_HUMAN_APPROVAL',
        summary: { coordinator: { model_review_warning: true, model_review_state: 'COMPLETED', model_findings: ['Review source calibration evidence.'] }, agent_count: 9 },
        steps: [
          { step_key: 'evidence_quality', agent_id: 'farmweave.agent.observation-quality', role: 'EVIDENCE_QUALITY', status: 'COMPLETED', duration_ms: 3, output: { status: 'PASS', authority: 'ADVISORY_ONLY', execution_enabled: false } },
          { step_key: 'llm_field_analyst', agent_id: 'farmweave.agent.llm-field-analyst', role: 'AI_SPECIALIST', status: 'COMPLETED', duration_ms: 12, output: { summary: 'Review the sensor record.', uncertainties: ['Calibration remains unverified.'], recommendation: 'REVIEW_EVIDENCE', authority: 'ADVISORY_ONLY', execution_enabled: false } },
          { step_key: 'llm_challenger', agent_id: 'farmweave.agent.llm-challenger', role: 'AI_CRITIC', status: 'COMPLETED', duration_ms: 14, output: { issues: ['Inspect source calibration evidence.'], risk_level: 'HIGH', authority: 'ADVISORY_ONLY', execution_enabled: false } },
        ],
      },
    },
    observations: [{ ...baseObservation, evidence_class: 'SIMULATED' }],
  });
  assert.match(html, /Agent Studio/);
  assert.match(html, /Team topology/);
  assert.match(html, /Run inspector/);
  assert.match(html, /evidence_quality/);
  assert.match(html, /Inspect source calibration evidence\./);
  assert.match(html, /Calibration remains unverified\./);
  assert.match(html, /Review source calibration evidence\./);
  assert.match(html, /Additional model review warning/);
  assert.match(html, /Configured · connection not verified/);
  assert.match(html, /Evidence Quality Agent/);
  assert.match(html, /Configured · connection not verified/);
});

test('Agent Studio visibly renders all ten specialist roles, run history, events and the NEXUS bridge', () => {
  const registry = [
    ['observation-quality','evidence_quality'], ['sensor-semantics','sensor_semantics'], ['capability-matcher','capability_match'],
    ['inspection-intent','inspection_intent'], ['independent-critic','independent_critic'], ['llm-field-analyst','llm_field_analyst'],
    ['llm-safety-challenger','llm_challenger'], ['nexus-advisor','nexus_advisor'], ['policy-gate','policy_gate'], ['mission-coordinator','coordinator'],
  ].map(([suffix]) => ({ id: `farmweave.agent.${suffix}`, name: suffix, provider: suffix === 'nexus-advisor' ? 'NEXUS' : 'FarmWeave Native', role: suffix.toUpperCase(), mode: suffix.includes('llm') || suffix === 'nexus-advisor' ? 'EXTERNAL_ADVISORY' : 'MULTI_AGENT', state: 'READY', trust_status: 'BUILT_IN_CODE', authority: 'ADVISORY_ONLY', execution_enabled: false }));
  const steps = ['evidence_quality','sensor_semantics','capability_match','inspection_intent','independent_critic','llm_field_analyst','llm_challenger','nexus_advisor','policy_gate','coordinator'].map((step_key) => ({ step_key, agent_id: `farmweave.agent.${step_key.replaceAll('_','-')}`, role: step_key.toUpperCase(), status: 'COMPLETED', duration_ms: 2, output: { status: 'PASS', authority: 'ADVISORY_ONLY' } }));
  const html = renderPage('agents', { agents: registry, observations: [{ ...baseObservation, evidence_class: 'SIMULATED' }], agentOrchestration: {
    orchestration_version: '1.1.0', recent_runs: [{ id: 'run-1', observation_id: 'OBS-TEST-001', status: 'COMPLETED', started_at: '2026-12-17T08:00:00Z', step_counts: { total: 10, completed: 10, failed: 0, skipped: 0 } }],
    latest_run: { id: 'run-1', status: 'COMPLETED', decision: 'WAITING_FOR_HUMAN_APPROVAL', summary: { coordinator: { nexus_review_findings: ['NEXUS recommends source verification.'] } }, steps, events: [{ event_type: 'RUN_CREATED', actor_id: 'local_operator', occurred_at: '2026-12-17T08:00:00Z' }] },
    policy: { nexus_enabled: true, nexus_mode: 'debate', nexus_base_host: '127.0.0.1', nexus_connection_verified: false, max_parallel_agents: 4 },
  } });
  for (const key of ['evidence_quality','sensor_semantics','capability_match','inspection_intent','independent_critic','llm_field_analyst','llm_challenger','nexus_advisor','policy_gate','coordinator']) assert.match(html, new RegExp(`data-agent-key="${key}"`));
  assert.match(html, /NEXUS Enterprise AI Agent/);
  assert.match(html, /ADVISORY_READ_ONLY/);
  assert.match(html, /data-action="run-team"/);
  assert.match(html, /data-action="view-agent-run"/);
  assert.match(html, /Orchestration event log/);
  assert.match(html, /NEXUS recommends source verification/);
});

test('NEXUS health probe is visible only to supervisors and explicitly says it does not test inference', () => {
  const base = {
    agents: [{ id: 'farmweave.agent.nexus-advisor', name: 'NEXUS Advisory Agent', state: 'CONFIGURED_NOT_PROBED', provider: 'NEXUS', authority: 'ADVISORY_ONLY', execution_enabled: false }],
    observations: [],
    agentOrchestration: { recent_runs: [], policy: { nexus_enabled: true, nexus_mode: 'debate', nexus_base_host: '127.0.0.1', nexus_connection_verified: false, nexus_probe_status: 'NOT_PROBED' } },
  };
  const supervisorHtml = renderPage('agents', { ...base, user: { role: 'SUPERVISOR' } });
  assert.match(supervisorHtml, /data-action="probe-nexus"/);
  assert.match(supervisorHtml, /Health check only; no model call/);
  const demoHtml = renderPage('agents', { ...base, user: { role: 'DEMO' } });
  assert.doesNotMatch(demoHtml, /data-action="probe-nexus"/);
  const operatorHtml = renderPage('agents', { ...base, user: { role: 'OPERATOR' } });
  assert.doesNotMatch(operatorHtml, /data-action="probe-nexus"/);
});

test('Agent Studio strings are translated in English, Simplified Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['agentStudioTitle','agentStudioTeamTitle','agentWaveEvidence','agentWaveReasoning','agentWaveReview','agentWaveGovernance','agentTeamTopology','agentRunInspector','agentRunHistory','nexusBridgeSubtitle','nexusReadOnlyBoundary','nexusProbeButton','nexusProbeNotInference','nexusProbeSuccess','nexusProbeFailure','agentEventLog','runFullAgentTeam','agentName_nexus_advisor'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('multi-agent runtime labels are translated in English Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['multiAgentRuntimeTitle','multiAgentRuntimeSubtitle','agentRunDecision','agentRunSteps','specialistName','agentRole','agentDuration','noMultiAgentRuns','modelAgentsConfigNote','modelSpecialistsConfigured','modelReviewWarning','modelReviewState','modelReviewState_COMPLETED','modelReviewState_PARTIAL','modelReviewState_DEGRADED','modelReviewState_DISABLED_OR_UNAVAILABLE'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('agent page separates built-in agent from unverified external candidates', () => {
  const html = renderPage('agents', { agents: [
    { id: 'native', name: 'FarmWeave Inspector', provider: 'FarmWeave', version: '1.0', mode: 'DETERMINISTIC', state: 'READY', trust_status: 'BUILT_IN_CODE', authority: 'ADVISORY_ONLY', connected: true, permissions: ['read:observations'] },
    { id: 'candidate', name: 'Field Agent', provider: 'Example', version: '1.0', mode: 'A2A', state: 'REGISTERED_UNVERIFIED', trust_status: 'UNVERIFIED', authority: 'ADVISORY_ONLY', connected: false, execution_enabled: false, permissions: ['read:observations'], declared_capabilities: ['farmweave.read.observations'], note: 'Metadata-only candidate.' },
  ] });
  assert.match(html, /External agent candidates/);
  assert.match(html, /Metadata-only candidate/);
  assert.match(html, /register-agent-candidate/);
  assert.match(html, /Not connected/);
});

test('agent candidate form has no endpoint or credential fields', () => {
  const html = agentCandidateDialog();
  assert.match(html, /agentCandidateName/);
  assert.match(html, /agentCandidateTransport/);
  assert.match(html, /agentCandidateCapabilities/);
  assert.doesNotMatch(html, /id="(agentEndpoint|agentApiKey|agentToken)"/);
  assert.match(html, /No remote endpoint/);
});

test('missions page exposes manual execution deadline sweep control', () => {
  const html = renderPage('missions', { missions: [], missionsFilter: 'all' });
  assert.match(html, /data-action="sweep-expired"/);
  assert.match(html, /Run deadline check now/);
});

test('new capability and agent registry texts are translated in English Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['capabilitiesTitle','capabilitiesSubtitle','skillRegistry','capabilityDefinitions','runtimeCapabilityManifest', 'registerAgentCandidate','externalAgentCandidates','agentCandidateIntro','agentCandidateMetadataOnly','checkExecutionDeadlines','executionDeadlinesExpired','noExecutionDeadlinesExpired'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('accepted asynchronous simulator mission exposes one-step execution controls and numbered events', () => {
  const accepted = missionDialog({
    id: 'mission-async-1', status: 'ACCEPTED', title: 'Async simulated inspection',
    summary: 'Awaiting adapter execution events.', source_observation_id: 'OBS-ASYNC',
    tasks: [], events: [], decisions: [], evidence: [], asset: { name: 'Reference UGV' }, preflight_runs: [],
    commands: [{
      id: 'command-async-1', status: 'ACKNOWLEDGED', adapter_id: 'adapter-sim-inspection-v1',
      acknowledgements: [{ state: 'ACCEPTED' }], execution_events: [], simulator_step_available: true, next_event_sequence: 1,
    }],
  });
  assert.match(accepted, /Waiting for execution events/);
  assert.match(accepted, /Advance simulated step/);
  assert.match(accepted, /data-action="advance-simulator"/);
  assert.match(accepted, /data-mission-id="mission-async-1"/);
  assert.match(accepted, /data-sequence-no="1"/);

  const running = missionDialog({
    id: 'mission-async-1', status: 'RUNNING', summary: 'Execution in progress.',
    source_observation_id: 'OBS-ASYNC', tasks: [], events: [], decisions: [], evidence: [], asset: null,
    commands: [{
      id: 'command-async-1', status: 'RUNNING', adapter_id: 'adapter-sim-inspection-v1',
      acknowledgements: [{ state: 'ACCEPTED' }],
      execution_events: [{ state: 'RUNNING', sequence_no: 1, occurred_at: '2026-12-16T10:00:00Z' }],
      simulator_step_available: true,
    }],
  });
  assert.match(running, /#1 RUNNING/);
  assert.match(running, /data-action="advance-simulator"/);

  const completed = missionDialog({
    id: 'mission-async-1', status: 'COMPLETED', summary: 'Finished in simulator.',
    source_observation_id: 'OBS-ASYNC', tasks: [], events: [], decisions: [], evidence: [], asset: null,
    commands: [{
      id: 'command-async-1', status: 'COMPLETED', adapter_id: 'adapter-sim-inspection-v1',
      acknowledgements: [{ state: 'ACCEPTED' }],
      execution_events: [
        { state: 'RUNNING', sequence_no: 1, occurred_at: '2026-12-16T10:00:00Z' },
        { state: 'COMPLETED', sequence_no: 2, occurred_at: '2026-12-16T10:00:01Z' },
      ], simulator_step_available: false,
    }],
  });
  assert.match(completed, /#1 RUNNING → #2 COMPLETED/);
  assert.doesNotMatch(completed, /data-action="advance-simulator"/);
});

test('asynchronous simulator labels are translated in English, Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['asyncSimulatorNote', 'awaitingExecutionEvents', 'advanceSimulatorStep', 'simulatorStepRunning', 'simulatorStepCompleted', 'simulatorStepFailed'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('missions page renders scheduled deadline monitor status and last-run information', () => {
  const html = renderPage('missions', {
    missions: [], missionsFilter: 'all',
    health: { maintenance_monitor: {
      state: 'RUNNING', enabled: true, interval_seconds: 5,
      check_count: 12, last_expired_count: 1, total_expired_count: 3,
      last_completed_at: '2026-12-16T11:45:00Z', last_error: null,
      policy: 'MARK_UNKNOWN_NO_AUTOMATIC_RETRY',
    } },
  });
  assert.match(html, /Automatic deadline monitor/);
  assert.match(html, /Running/);
  assert.match(html, /Interval/);
  assert.match(html, /Checks/);
  assert.match(html, /Expired commands/);
  assert.match(html, /2026/);
  assert.match(html, /Automatic retry is never performed/);
});

test('scheduled maintenance monitor labels are translated in English Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['automaticDeadlineMonitor','monitorRunning','monitorDegraded','monitorStopped','monitorStopping','monitorStarting','monitorNotStarted','monitorInterval','monitorCycles','monitorExpiredTotal','monitorLastRun','monitorPolicy','checkExecutionDeadlines'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('missions page renders persisted maintenance run history and summary', () => {
  const html = renderPage('missions', {
    missions: [], missionsFilter: 'all',
    health: { maintenance_monitor: {
      state: 'RUNNING', enabled: true, interval_seconds: 15,
      check_count: 4, last_expired_count: 0, total_expired_count: 1,
      last_completed_at: '2026-12-16T12:00:00Z', last_duration_ms: 12,
      last_run_id: 'MNT-LATEST', last_error: null,
      policy: 'MARK_UNKNOWN_NO_AUTOMATIC_RETRY',
    } },
    maintenanceRuns: {
      summary: { total_runs: 12, succeeded_runs: 11, failed_runs: 1, interrupted_runs: 0 },
      runs: [{ id: 'MNT-1', trigger_source: 'SCHEDULED', status: 'SUCCEEDED', started_at: '2026-12-16T11:59:45Z', duration_ms: 12, expired_count: 0, error_code: null }],
    },
  });
  assert.match(html, /Deadline monitor history/);
  assert.match(html, /Scheduled/);
  assert.match(html, /Succeeded/);
  assert.match(html, /12 ms/);
  assert.match(html, /12 checks/);
});

test('maintenance history interface labels are translated in English Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['maintenanceHistory', 'startedAt', 'trigger', 'triggerScheduled', 'triggerManual', 'maintenanceSucceeded', 'maintenanceInterrupted', 'expiredCommandsShort', 'duration', 'errorCode', 'noMaintenanceRuns'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('Robot Connect page renders runtime conformance, unverified heartbeat liveness and audit history', () => {
  const html = renderPage('robot-connect', {
    robotConnect: {
      adapters: [], integrations: [], robot_assets: [],
      runtime_adapters: [{
        adapter_id: 'adapter-sim-inspection-v1', adapter_version: '0.1.0', asset_id: 'UGV-SIM-001',
        execution_mode: 'SIMULATOR_ASYNC', runtime_status: 'REGISTERED_IN_PROCESS',
        capabilities: ['farmweave.simulation.visual_inspection'],
        health: { connection_state: 'SIMULATOR_READY', evidence_class: 'SIMULATED', physical_device_connected: false },
      }],
      device_status: { devices: [{
        integration_id: 'RINT-1', asset_id: 'UGV-2', asset_name: 'Field UGV', adapter_name: 'External ROS bridge',
        protocol_family: 'ROS2', liveness: 'RECENT_REPORT_ONLINE', age_seconds: 2.4,
        last_heartbeat: { received_at: '2026-12-17T01:00:00Z' },
      }] },
      conformance_runs: [{ id: 'CONF-1', adapter_id: 'adapter-sim-inspection-v1', status: 'PASS', checks_passed: 9, checks_total: 9, created_at: '2026-12-17T01:00:00Z', result: { dispatch_invoked: false } }],
      summary: {},
    },
  });
  assert.match(html, /Runtime adapter health and contract checks/);
  assert.match(html, /data-action="run-adapter-conformance"/);
  assert.match(html, /Device heartbeat reports/);
  assert.match(html, /Recently reported ONLINE/);
  assert.match(html, /Adapter conformance history/);
  assert.match(html, /No dispatch, no transport connection/);
});

test('Robot Connect heartbeat and conformance interface labels are translated in all three languages', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['runtimeHealthSection','conformanceReadOnlyNote','heartbeatUnverifiedNote','heartbeatTransportNote','deviceHeartbeatSection','noHeartbeatIntegrations','heartbeatAge','lastHeartbeat','connectionState','physicalDeviceVerified','runConformance','conformanceNoExecution','conformanceHistory','noConformanceRuns','checksPassed','dispatchInvoked','conformanceFinished','conformancePassed','conformanceFailed','livenessNoHeartbeat','livenessStale','livenessReportedOnline','livenessReportedDegraded','livenessReportedOffline'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('multi-provider model gateway renders routes, provider catalog, discovery and usage safely', () => {
  const providers = [
    { id: 'mock', name: 'FarmWeave Local Mock', protocol: 'LOCAL', configured: true, supports_model_listing: false, default_model: 'farmweave-deterministic-mock', base_url: '', api_key_present: false, description: 'Offline local provider.' },
    { id: 'openai', name: 'OpenAI', protocol: 'OPENAI_CHAT', configured: true, supports_model_listing: true, default_model: 'gpt-model-from-account', base_url: 'https://api.openai.com/v1', api_key_present: true, description: 'Server-side OpenAI connection.' },
    { id: 'anthropic', name: 'Anthropic Claude', protocol: 'ANTHROPIC_MESSAGES', configured: false, supports_model_listing: true, default_model: '', base_url: 'https://api.anthropic.com', api_key_present: false, description: 'Native Claude messages.' },
  ];
  const html = renderPage('models', {
    user: { role: 'SUPERVISOR' },
    observations: [{ id: 'OBS-PROBE-1' }],
    modelStatus: { provider: 'mock', display_name: 'Mock Provider', model: 'farmweave-deterministic-mock', configured: true },
    modelProviderCatalog: { providers, routes: {
      default: { scope: 'default', provider_id: 'openai', model_id: 'gpt-model-from-account' },
      chat: { scope: 'chat', provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      agents: { scope: 'agents', provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      transcription: { scope: 'transcription', provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
    } },
    modelUsage: { totals: { requests: 14, succeeded: 12, failed: 2, total_tokens: 3000 }, by_provider: [], recent: [] },
    modelProviderModels: { openai: { models_listed: 1, models: [{ id: 'gpt-model-from-account', name: 'Account model' }] } },
    modelProbe: { status: 'REACHABLE_MODEL_AVAILABLE', reachable: true, model_available: true, provider: 'openai', note: 'Metadata endpoint reachable.' },
  });
  assert.match(html, /data-action="model-provider-discover" data-provider="openai"/);
  assert.match(html, /data-action="model-provider-probe" data-provider="openai"/);
  assert.match(html, /data-action="save-model-route" data-scope="default"/);
  assert.match(html, /data-route-provider="chat"/);
  assert.match(html, /Anthropic Claude/);
  assert.match(html, /Account model/);
  assert.match(html, /Usage and performance/);
  assert.match(html, /Keys saved in the encrypted local vault take priority/);
  assert.doesNotMatch(html, /secret-test-key|sk-[A-Za-z0-9]{12,}/);
});


test('Model Gateway clearly separates metadata reachability from live inference activation', () => {
  const html = renderPage('models', {
    user: { role: 'SUPERVISOR' },
    modelStatus: { provider: 'mock', display_name: 'FarmWeave Local Mock', model: 'farmweave-deterministic-mock', configured: true },
    chatModelStatus: { provider: 'mock', display_name: 'FarmWeave Local Mock', model: 'farmweave-deterministic-mock', configured: true },
    modelProviderCatalog: { providers: [
      { id: 'mock', name: 'FarmWeave Local Mock', configured: true, default_model: 'farmweave-deterministic-mock', can_configure: false },
      { id: 'openrouter', name: 'OpenRouter', configured: true, default_model: 'nvidia/nemotron-3-ultra-550b-a55b:free', can_configure: true },
    ], routes: {
      default: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      chat: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      agents: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
    } },
    modelRuntimeSettings: { effective_agent_models_enabled: false },
    modelUsage: { totals: {}, by_provider: [], recent: [] },
  });
  assert.match(html, /Test inference and activate the model/);
  assert.match(html, /id="modelActivationProvider"/);
  assert.match(html, /id="modelActivationModel"/);
  assert.match(html, /id="modelEnableAgentTeam"/);
  assert.match(html, /data-action="activate-model-provider"/);
  assert.match(html, /Discover models and Test metadata access only query provider metadata/);
  assert.match(html, /nvidia\/nemotron-3-ultra-550b-a55b:free/);
  assert.match(html, /specialist-specific model overrides are preserved/);
});

test('Agent Studio displays the chat route, not the unrelated default route, and explains Mock fallback', () => {
  const html = renderPage('agents', {
    user: { role: 'SUPERVISOR' },
    modelStatus: { provider: 'openrouter', display_name: 'OpenRouter', model: 'nvidia/nemotron-3-ultra-550b-a55b:free', configured: true },
    chatModelStatus: { provider: 'mock', display_name: 'FarmWeave Local Mock', model: 'farmweave-deterministic-mock', configured: true },
    agents: [], agentOrchestration: {}, observations: [], settings: {},
    agentChatProfiles: [{ key: 'team', name: 'FarmWeave Team' }],
    agentChatConversations: [], agentChatMemory: [],
    agentChatCurrent: { id: 'chat-route-test', agent_key: 'team', messages: [] },
    agentChatDraft: '', agentChatDraftAttachments: [], agentChatBusy: false, agentChatTeamBusy: false,
  });
  assert.match(html, /FarmWeave Local Mock/);
  assert.match(html, /data-action="open-model-gateway"/);
  assert.match(html, /saved API key or successful metadata lookup does not activate model chat/);
  assert.doesNotMatch(html, /OpenRouter · nvidia\/nemotron-3-ultra-550b-a55b:free/);
});

test('Agent Studio distinguishes configured remote routes from inference-verified routes', () => {
  const unverified = renderPage('agents', {
    user: { role: 'SUPERVISOR' },
    chatModelStatus: { provider: 'openrouter', display_name: 'OpenRouter', model: 'nvidia/nemotron-3-ultra-550b-a55b:free', configured: true, inference_activated: false },
    agents: [], agentOrchestration: {}, observations: [], settings: {},
    agentChatProfiles: [{ key: 'team', name: 'FarmWeave Team' }],
    agentChatConversations: [], agentChatMemory: [],
    agentChatCurrent: { id: 'chat-unverified', agent_key: 'team', messages: [] },
    agentChatDraft: '', agentChatDraftAttachments: [], agentChatBusy: false, agentChatTeamBusy: false,
  });
  assert.match(unverified, /OpenRouter · nvidia\/nemotron-3-ultra-550b-a55b:free/);
  assert.match(unverified, /Configured · inference not verified/);
  assert.match(unverified, /data-action="open-model-gateway"/);
  const verified = renderPage('agents', {
    user: { role: 'SUPERVISOR' },
    chatModelStatus: { provider: 'openrouter', display_name: 'OpenRouter', model: 'nvidia/nemotron-3-ultra-550b-a55b:free', configured: true, inference_activated: true },
    agents: [], agentOrchestration: {}, observations: [], settings: {},
    agentChatProfiles: [{ key: 'team', name: 'FarmWeave Team' }],
    agentChatConversations: [], agentChatMemory: [],
    agentChatCurrent: { id: 'chat-verified', agent_key: 'team', messages: [] },
    agentChatDraft: '', agentChatDraftAttachments: [], agentChatBusy: false, agentChatTeamBusy: false,
  });
  assert.match(verified, /Inference verified/);
  assert.doesNotMatch(verified, /configured but has not passed an inference test/);
});

test('model activation guidance is translated in English, Simplified Chinese and Arabic', () => {
  const previousDocument = globalThis.document;
  globalThis.document = { documentElement: { dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['modelActivationTitle', 'modelActivationMetadataDifference', 'modelActivationSafety', 'modelActivationRoleOverrides', 'modelActivationButton', 'modelActivationFailed', 'modelActivationConfiguredNotActive', 'chatLocalProviderHelp', 'chatProviderConnected', 'chatProviderNeedsActivation', 'chatRemoteProviderUnverified'];
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const language of ['zh-CN', 'ar']) {
    setLanguage(language);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${language} missing ${key}`);
      assert.notEqual(t(key), english[key], `${language} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  if (previousDocument === undefined) delete globalThis.document; else globalThis.document = previousDocument;
  delete globalThis.localStorage;
});

test('model provider management is read-only for operator accounts', () => {
  const html = renderPage('models', {
    user: { role: 'OPERATOR' },
    modelStatus: { provider: 'mock', display_name: 'Mock Provider', model: 'farmweave-deterministic-mock', configured: true },
    modelProviderCatalog: { providers: [{ id: 'openai', name: 'OpenAI', protocol: 'OPENAI_CHAT', configured: true, supports_model_listing: true, default_model: 'gpt-model', base_url: 'https://api.openai.com/v1', api_key_present: true, description: 'Provider.' }], routes: { default: { provider_id: 'openai', model_id: 'gpt-model' } } },
  });
  assert.match(html, /Supervisor access required/);
  assert.doesNotMatch(html, /data-action="model-provider-probe"/);
  assert.doesNotMatch(html, /data-action="save-model-route"/);
});

test('model gateway interface labels are translated in English, Chinese and Arabic', () => {
  globalThis.document = { documentElement: { dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  for (const language of ['en', 'zh-CN', 'ar']) {
    setLanguage(language);
    assert.notEqual(t('modelRoutingTitle'), 'modelRoutingTitle');
    assert.notEqual(t('modelProviderCatalogTitle'), 'modelProviderCatalogTitle');
    assert.notEqual(t('modelSecretBoundaryText'), 'modelSecretBoundaryText');
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('REST external-agent candidates expose a test action only when a simulated observation exists', () => {
  const withSample = renderPage('agents', {
    agents: [{ id: 'candidate-1', name: 'Local REST Agent', provider: 'Test', version: '1.0.0', mode: 'REST_ADAPTER', state: 'REGISTERED_UNVERIFIED', permissions: ['read:observations', 'propose:missions'], trust_status: 'UNVERIFIED', connected: false, execution_enabled: false }],
    observations: [{ id: 'OBS-SIM-1', evidence_class: 'SIMULATED' }],
    settings: { test_agent_gateway: { configured: true } },
  });
  assert.match(withSample, /data-action="test-external-agent"/);
  assert.match(withSample, /data-observation-id="OBS-SIM-1"/);
  assert.match(withSample, /advisory|استشاري|建议/i);
  const notConfigured = renderPage('agents', {
    agents: [{ id: 'candidate-1', name: 'Local REST Agent', provider: 'Test', version: '1.0.0', mode: 'REST_ADAPTER', state: 'REGISTERED_UNVERIFIED', permissions: ['read:observations', 'propose:missions'], trust_status: 'UNVERIFIED', connected: false, execution_enabled: false }],
    observations: [{ id: 'OBS-SIM-1', evidence_class: 'SIMULATED' }],
    settings: { test_agent_gateway: { configured: false } },
  });
  assert.doesNotMatch(notConfigured, /data-action="test-external-agent"/);
  assert.match(notConfigured, /FARMW_TEST_AGENT_URL/);
  const withoutSample = renderPage('agents', {
    agents: [{ id: 'candidate-1', name: 'Local REST Agent', provider: 'Test', version: '1.0.0', mode: 'REST_ADAPTER', state: 'REGISTERED_UNVERIFIED', permissions: ['read:observations', 'propose:missions'], trust_status: 'UNVERIFIED', connected: false, execution_enabled: false }],
    observations: [], settings: { test_agent_gateway: { configured: true } },
  });
  assert.doesNotMatch(withoutSample, /data-action="test-external-agent"/);
});


test('v0.9.1 model and agent gateway interface strings exist in all supported languages', () => {
  const originalDocument = globalThis.document;
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  for (const language of ['en', 'zh-CN', 'ar']) {
    setLanguage(language);
    for (const key of ['testProviderConnection', 'modelProbeFinished', 'providerReachable', 'modelAvailable', 'testExternalAgent', 'externalAgentTestFinished', 'externalAgentTestSetup', 'externalAgentTestBoundary']) {
      assert.notEqual(t(key), key, `${language} missing ${key}`);
    }
  }
  setLanguage('en');
  if (originalDocument === undefined) delete globalThis.document;
  else globalThis.document = originalDocument;
});


test('local supervisor account panel appears only for supervisors', () => {
  const supervisor = renderPage('settings', {
    user: { id: 'u-super', role: 'SUPERVISOR' },
    users: [{ id: 'u-super', username: 'supervisor', display_name: 'Supervisor', role: 'SUPERVISOR', is_active: true }, { id: 'u-op', username: 'operator', display_name: 'Operator', role: 'OPERATOR', is_active: true }],
    settings: {},
  });
  assert.match(supervisor, /Local accounts|الحسابات المحلية|本地账户/);
  assert.match(supervisor, /data-action="create-user"/);
  assert.match(supervisor, /data-action="deactivate-user"/);
  const operator = renderPage('settings', { user: { id: 'u-op', role: 'OPERATOR' }, users: [], settings: {} });
  assert.doesNotMatch(operator, /data-action="create-user"/);
  assert.doesNotMatch(operator, /data-action="deactivate-user"/);
});

test('supervisor-only mission and safety controls are explicitly marked in rendered HTML', () => {
  const mission = renderPage('missions', { missions: [{ id: 'M-1', title: 'Review task', status: 'WAITING_APPROVAL', updated_at: '2026-12-17T00:00:00Z' }] });
  assert.match(mission, /data-supervisor-only/);
  const safety = renderPage('safety', { safetyStatus: { dispatch_inhibited: true, physical_estop_available: false } });
  assert.match(safety, /data-supervisor-only/);
});

test('authentication setup strings exist in all three UI languages', () => {
  const originalDocument = globalThis.document;
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  const keys = ['authSetupTitle', 'authSetupIntro', 'authSetupHelp', 'authLoginTitle', 'authUsername', 'authPassword', 'authCreateSupervisor', 'authSignIn', 'authLogout', 'authRoleSupervisor', 'authRoleOperator', 'authUsersTitle', 'authCreateOperator', 'authSessionExpired', 'authSupervisorRequired'];
  for (const language of ['en', 'zh-CN', 'ar']) {
    setLanguage(language);
    for (const key of keys) assert.notEqual(t(key), key, `${language} missing ${key}`);
  }
  setLanguage('en');
  if (originalDocument === undefined) delete globalThis.document;
  else globalThis.document = originalDocument;
});

test('HTML and API client provide an authentication gate and CSRF header for writes', () => {
  const html = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const apiSource = readFileSync(new URL('../web/js/api.js', import.meta.url), 'utf8');
  const appSource = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  assert.match(html, /id="authGate"/);
  assert.match(html, /id="logoutButton"/);
  assert.match(apiSource, /X-CSRF-Token/);
  assert.match(apiSource, /authBootstrap/);
  assert.match(appSource, /authStatus/);
  assert.match(appSource, /showAuthGate\("login"\)/);
});


test("supervisor settings exposes password reset for managed accounts", () => {
  const supervisorHtml = renderPage('settings', {
    user: { id: 'sup-1', role: 'SUPERVISOR' },
    users: [{ id: 'op-1', username: 'operator', display_name: 'Operator', role: 'OPERATOR', is_active: true }],
  });
  assert.match(supervisorHtml, /reset-user-password/);
  const operatorHtml = renderPage('settings', {
    user: { id: 'op-1', role: 'OPERATOR' }, users: [],
  });
  assert.doesNotMatch(operatorHtml, /auth-team-panel/);
});

test("password reset dialog strings are translated in all supported languages", () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  for (const language of ['en', 'zh-CN', 'ar']) {
    setLanguage(language);
    assert.ok(t('authResetPassword'));
    assert.ok(t('authResetPasswordTitle'));
    assert.ok(t('authPasswordReset'));
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test("both roles receive self-service password change UI in Settings", () => {
  for (const role of ['OPERATOR', 'SUPERVISOR']) {
    const html = renderPage('settings', { user: { id: 'user-1', username: 'worker', display_name: 'Worker', role }, users: [] });
    assert.match(html, /change-own-password/);
    assert.match(html, /My account|حسابي|我的账户/);
  }
});

test("self-service password change labels are translated in all supported languages", () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['authChangePassword', 'authChangePasswordTitle', 'authCurrentPassword', 'authNewPassword', 'authPasswordChangedLogin'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const language of ['zh-CN', 'ar']) {
    setLanguage(language);
    for (const key of keys) assert.notEqual(t(key), english[key], `${language} translation missing for ${key}`);
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});

test('first-run setup creates the first supervisor without token UI in all languages', () => {
  const source = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /name="token"/);
  assert.doesNotMatch(source, /show_setup_token_windows\.bat/);
  assert.doesNotMatch(source, /bootstrap_token_invalid/);
  assert.match(source, /authSetupHelp/);
  const originalDocument = globalThis.document;
  const originalStorage = globalThis.localStorage;
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  try {
    for (const language of ['en', 'zh-CN', 'ar']) {
      setLanguage(language);
      const message = t('authSetupHelp');
      assert.ok(message && message.length > 10, `missing first-account guidance for ${language}`);
      assert.notEqual(message, 'authSetupHelp');
    }
  } finally {
    setLanguage('en');
    if (originalDocument === undefined) delete globalThis.document; else globalThis.document = originalDocument;
    if (originalStorage === undefined) delete globalThis.localStorage; else globalThis.localStorage = originalStorage;
  }
});

test('diagnostics support is exposed as a local command and never returns setup secrets', () => {
  const source = readFileSync(new URL('../run.py', import.meta.url), 'utf8');
  assert.match(source, /--doctor/);
  assert.match(source, /--show-setup-token/);
  assert.match(source, /No credentials or setup-token values are displayed/);
});


test('first-run and login gates expose a translated guest demo path without creating credentials', () => {
  const main = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  const api = readFileSync(new URL('../web/js/api.js', import.meta.url), 'utf8');
  const html = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  assert.match(main, /id="demoContinueButton"/);
  assert.match(main, /api\.authDemo\(\)/);
  assert.match(main, /status\.authenticated\) await enterWorkspace\(status\.user\)/);
  assert.match(api, /authDemo: \(\) => apiRequest\("\/api\/auth\/demo"/);
  assert.match(html, /id="demoModeBanner"/);
  assert.match(main, /role === "DEMO"/);

  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['authContinueDemo','authDemoIntro','demoGuestRole','demoModeNotice','demoSessionStarted','demoNoAccount'];
  const en = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), en[key], `${locale} falls back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('demo settings view does not offer a password change for an accountless guest', () => {
  const html = renderPage('settings', { user: { id: 'demo-guest', username: 'demo', display_name: 'Demo guest', role: 'DEMO' }, settings: {} });
  assert.match(html, /This temporary guest session has no stored username or password/);
  assert.doesNotMatch(html, /data-action="change-own-password"/);
});


test('tokenless Supervisor account form is primary and guest Demo remains secondary', () => {
  const source = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  const formTemplate = source.indexOf('<form class="auth-gate-form"');
  const demoAction = source.indexOf('${help}${demoAction}', formTemplate);
  assert.ok(formTemplate >= 0 && demoAction > formTemplate);
  assert.match(source, /innerHTML = `\$\{lang\}<form/);
});


test('Settings exposes sensor adapter conformance and declared measurement quantities', () => {
  const html = renderPage('settings', {
    user: { id: 'demo-guest', username: 'demo', display_name: 'Demo guest', role: 'DEMO' },
    settings: { sensor_adapters: [
      { state: 'SIMULATOR_ONLY', supported_quantities: ['soil_moisture'], conformance: { status: 'PASS', checks_passed: 9, checks_total: 9 } },
      { state: 'LOCAL_INGRESS_AVAILABLE' },
    ] },
  });
  assert.match(html, /Sensor adapter conformance/);
  assert.match(html, /PASS \(9\/9\)/);
  assert.match(html, /soil_moisture/);
});

test('Sensor adapter settings labels are translated in English, Simplified Chinese and Arabic', () => {
  const originalDocument = globalThis.document;
  const originalStorage = globalThis.localStorage;
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  try {
    const keys = ['sensorAdapterContract', 'sensorQuantities'];
    const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
    for (const locale of ['zh-CN', 'ar']) {
      setLanguage(locale);
      for (const key of keys) {
        assert.notEqual(t(key), key, `${locale} is missing ${key}`);
        assert.notEqual(t(key), english[key], `${locale} falls back to English for ${key}`);
      }
    }
  } finally {
    setLanguage('en');
    if (originalDocument === undefined) delete globalThis.document; else globalThis.document = originalDocument;
    if (originalStorage === undefined) delete globalThis.localStorage; else globalThis.localStorage = originalStorage;
  }
});


test('sidebar navigation delegates clicks from Workspace, Intelligence and System groups', () => {
  const agentButton = { dataset: { page: 'agents' } };
  const sideBar = {
    handler: null,
    addEventListener(type, handler) { assert.equal(type, 'click'); this.handler = handler; },
    removeEventListener(type, handler) { if (this.handler === handler) this.handler = null; },
    contains(node) { return node === agentButton; },
  };
  const navigated = [];
  const dispose = bindSidebarNavigation(sideBar, (page) => navigated.push(page));
  sideBar.handler({ target: { closest: (selector) => { assert.equal(selector, '.nav-item[data-page]'); return agentButton; } } });
  assert.deepEqual(navigated, ['agents']);
  // Ignore an element that merely looks like a nav item but is outside the sidebar.
  sideBar.handler({ target: { closest: () => ({ dataset: { page: 'settings' } }) } });
  assert.deepEqual(navigated, ['agents']);
  dispose();
  assert.equal(sideBar.handler, null);
});

test('sidebar navigation keeps visual and accessible current-page state synchronized', () => {
  const makeItem = (page) => ({
    dataset: { page }, attrs: {}, classes: new Set(),
    classList: { toggle(name, active) { if (active) this.owner.classes.add(name); else this.owner.classes.delete(name); }, owner: null },
    setAttribute(name, value) { this.attrs[name] = value; },
    removeAttribute(name) { delete this.attrs[name]; },
  });
  const agents = makeItem('agents'); const overview = makeItem('overview');
  agents.classList.owner = agents; overview.classList.owner = overview;
  const sidebar = { querySelectorAll: (selector) => { assert.equal(selector, '.nav-item[data-page]'); return [agents, overview]; } };
  updateSidebarNavigation(sidebar, 'agents');
  assert.equal(agents.classes.has('is-active'), true);
  assert.equal(agents.attrs['aria-current'], 'page');
  assert.equal(overview.classes.has('is-active'), false);
  assert.equal(overview.attrs['aria-current'], undefined);
});

test('main application binds the shared navigation helper at the complete sidebar', () => {
  const main = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  assert.match(main, /bindSidebarNavigation\(\$\("#sidebar"\), navigate\)/);
  assert.match(main, /updateSidebarNavigation\(\$\("#sidebar"\), state\.page\)/);
  assert.doesNotMatch(main, /\$\("#mainNav"\)\.addEventListener\("click"/);
});

test('Agent Studio exposes specialist-team review, collaboration trace and saved workspace memory', () => {
  const html = renderPage('agents', {
    agents: [], agentOrchestration: {}, observations: [], settings: {}, user: { role: 'SUPERVISOR' },
    agentChatProfiles: [{ key: 'team', name: 'FarmWeave Team' }],
    agentChatConversations: [],
    agentChatMemory: [{ id: 'mem-1', title: 'North field note', content: 'Sensor is simulated.', tags: ['sensor'], verification_status: 'USER_UNVERIFIED' }],
    agentChatCurrent: { id: 'chat-team-test', agent_key: 'team', messages: [{ id: 'usr-1', role: 'user', content: 'Inspect the crop leaf image.' }] },
    agentChatDraft: '', agentChatDraftAttachments: [], agentChatBusy: false, agentChatTeamBusy: false,
  });
  assert.match(html, /data-action="run-agent-team-chat"/);
  assert.match(html, /Plan &amp; run specialist team|Plan & run specialist team|خطّط وشغّل فريق المتخصصين/);
  assert.match(html, /Shared workspace memory|ذاكرة مساحة العمل المشتركة/);
  assert.match(html, /North field note/);
  const main = readFileSync(new URL('../web/js/main.js', import.meta.url), 'utf8');
  assert.match(main, /teamRunDataDisclosure/);
  assert.match(main, /teamRunImageNote/);
});

test('Agent Studio renders a persistent chat surface with image and voice controls', () => {
  const html = renderPage('agents', {
    agents: [], agentOrchestration: {}, observations: [], settings: {},
    agentChatProfiles: [
      { key: 'team', name: 'FarmWeave Team' },
      { key: 'sensor_analyst', name: 'Sensor Analyst' },
    ],
    agentChatConversations: [],
    agentChatCurrent: {
      id: 'chat-ui-test', agent_key: 'team', messages: [],
    },
    agentChatDraft: '', agentChatDraftAttachments: [], agentChatBusy: false,
  });
  assert.match(html, /id="agentChatComposer"/);
  assert.match(html, /id="agentChatAgentSelect"/);
  assert.match(html, /data-action="chat-attach"/);
  assert.match(html, /data-action="chat-camera"/);
  assert.match(html, /capture="environment"/);
  assert.match(html, /data-action="chat-dictate"/);
  assert.match(html, /data-action="chat-record"/);
  assert.match(html, /data-action="send-agent-chat"/);
  assert.match(html, /data-action="delete-agent-chat"/);
  assert.match(html, /agentChatMessages/);
  assert.match(html, /Model Gateway/);
  assert.match(html, /specialist role profiles|professional role profiles/i);
  assert.match(html, /advisory/i);
});

test('multi-agent data disclosure and image routing notices are translated in all UI languages', () => {
  const previousDocument = globalThis.document;
  globalThis.document = { documentElement: { dataset: {} } };
  try {
    for (const language of ['en', 'zh-CN', 'ar']) {
      setLanguage(language);
      assert.notEqual(t('teamRunDataDisclosure'), 'teamRunDataDisclosure', `${language} missing privacy notice`);
      assert.notEqual(t('teamRunImageNote', { count: 2 }), 'teamRunImageNote', `${language} missing image notice`);
      assert.match(t('teamRunImageNote', { count: 2 }), /2|٢/);
    }
    setLanguage('en');
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else globalThis.document = previousDocument;
  }
});

test('chat interface translations include attachment, audio, and error states in all languages', () => {
  const previousDocument = globalThis.document;
  globalThis.document = { documentElement: { dataset: {} } };
  try {
    for (const language of ['en', 'zh-CN', 'ar']) {
      setLanguage(language);
      for (const key of ['chatEmptyPrompt', 'chatUploadLimit', 'chatSpeechOutputUnavailable', 'chatTranscribe', 'chatRecordingUnsupported', 'chatRecordingTooLarge', 'chatTakePhoto', 'chatDeleteConversation', 'chatDeleteConfirm', 'chatRoleProfileNotice']) {
        assert.notEqual(t(key), key, `${language} is missing ${key}`);
      }
    }
    setLanguage('en');
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else globalThis.document = previousDocument;
  }
});

test('chat stylesheet defines responsive conversation and composer surfaces', () => {
  const css = readFileSync(new URL('../web/css/styles.css', import.meta.url), 'utf8');
  assert.match(css, /\.agent-chat-workspace\s*\{/);
  assert.match(css, /\.agent-chat-composer-wrap\s*\{/);
  assert.match(css, /\.chat-message\.is-assistant/);
  assert.match(css, /chat-recording-active/);
  assert.match(css, /@media\(max-width:700px\).*\.agent-chat-workspace/s);
});

test('model route exposes a separate billable inference test and displays bounded result text', () => {
  const providers = [
    { id: 'mock', name: 'FarmWeave Mock', protocol: 'LOCAL', configured: true, default_model: 'farmweave-deterministic-mock', description: 'Offline.' },
    { id: 'openai', name: 'OpenAI', protocol: 'OPENAI_RESPONSES_COMPAT', configured: true, default_model: 'gpt-test', api_key_present: true, description: 'API.' },
  ];
  const html = renderPage('models', {
    user: { role: 'SUPERVISOR' }, modelStatus: { provider: 'mock', model: 'farmweave-deterministic-mock' },
    modelProviderCatalog: { providers, routes: {
      default: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      chat: { provider_id: 'openai', model_id: 'gpt-test' },
      agents: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
      transcription: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' },
    } }, modelRouteDrafts: { chat: { provider_id: 'openai', model_id: 'gpt-test' } },
    modelGenerationTests: { chat: { ok: true, provider_name: 'OpenAI', model_id: 'gpt-test', text: 'FARMW_MODEL_TEST_OK', latency_ms: 120 } },
    modelUsage: { totals: {}, by_provider: [], recent: [] }, observations: [],
  });
  assert.match(html, /data-action="model-route-generation-test" data-scope="chat"/);
  assert.match(html, /Test model inference|Test model inference · may cost/);
  assert.match(html, /One real inference request was sent|provider billing may apply/);
  assert.match(html, /FARMW_MODEL_TEST_OK/);
});

test('model generation test interface strings are translated into all supported languages', () => {
  const previousDocument = globalThis.document;
  globalThis.document = { documentElement: { dataset: {} } };
  try {
    for (const language of ['en', 'zh-CN', 'ar']) {
      setLanguage(language);
      for (const key of ['modelTestGeneration', 'modelGenerationTesting', 'modelGenerationTestSucceeded', 'modelGenerationTestFailed', 'modelGenerationBillingNote']) {
        assert.notEqual(t(key), key, `${language} is missing ${key}`);
      }
    }
    setLanguage('en');
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else globalThis.document = previousDocument;
  }
});

test('Model Gateway exposes a supervisor credential form and configure actions for providers', () => {
  const html = renderPage('models', {
    user: { id: 'u-1', role: 'SUPERVISOR' },
    modelStatus: { provider: 'mock', model: 'farmweave-deterministic-mock', display_name: 'FarmWeave Local Mock' },
    modelProviderCatalog: {
      routes: { default: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' } },
      providers: [
        { id: 'openai', name: 'OpenAI', protocol: 'OPENAI_RESPONSES_COMPAT', configured: false, api_key_present: false, can_configure: true, key_required: true, credential_source: 'NONE', base_url: 'https://api.openai.com/v1' },
        { id: 'ollama', name: 'Ollama Local', protocol: 'OLLAMA_NATIVE', configured: true, api_key_present: false, can_configure: true, key_required: false, credential_source: 'NONE', base_url: 'http://127.0.0.1:11434' },
        { id: 'mock', name: 'FarmWeave Local Mock', protocol: 'LOCAL', configured: true, api_key_present: false, can_configure: false, key_required: false, credential_source: 'NONE', base_url: '' },
      ],
    },
    modelUsage: { totals: {}, by_provider: [], recent: [] },
  });
  assert.match(html, /id="modelCredentialPanel"/);
  assert.match(html, /id="modelCredentialProvider"/);
  assert.match(html, /id="modelCredentialApiKey" type="password"/);
  assert.match(html, /data-action="save-provider-credential"/);
  assert.match(html, /data-action="choose-provider-credential" data-provider="openai"/);
  assert.match(html, /OpenAI/);
  assert.match(html, /Ollama Local/);
});

test('Settings page links directly to the model provider credential manager', () => {
  const html = renderPage('settings', {
    user: { id: 'u-1', role: 'SUPERVISOR', username: 'admin' },
    settings: { version: '0.13.1', robot_adapters: [], sensor_adapters: [], model_gateway: { display_name: 'FarmWeave Local Mock', configured: true } },
  });
  assert.match(html, /data-action="open-model-gateway"/);
  assert.match(html, /Configure AI provider credentials|إعداد مفاتيح مزودي الذكاء الاصطناعي/);
});

test('Provider credential UI strings are translated in English, Chinese and Arabic', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['openModelGateway','modelCredentialManagerTitle','modelApiKeyLabel','modelBaseUrlLabel','modelCredentialSave','modelCredentialRemove','modelCredentialStorageNote','modelCredentialSaved','modelDemoLockedTitle','modelDemoLockedText','modelCredentialSettingsHint'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
  delete globalThis.document;
  delete globalThis.localStorage;
});


test('Guest Demo is told why provider key entry is unavailable', () => {
  const modelHtml = renderPage('models', { user: { id: 'demo-1', role: 'DEMO' } });
  assert.match(modelHtml, /Provider keys are disabled in guest Demo mode/);
  assert.doesNotMatch(modelHtml, /id="modelCredentialPanel"/);
  const settingsHtml = renderPage('settings', { user: { id: 'demo-1', role: 'DEMO' }, settings: { robot_adapters: [], sensor_adapters: [], model_gateway: {} } });
  assert.match(settingsHtml, /Demo is simulator-only and cannot save API keys/);
});

test('Every sidebar navigation entry renders its own page instead of falling back to overview', () => {
  const shell = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const pages = [...shell.matchAll(/data-page="([^"]+)"/g)].map((match) => match[1]);
  const expectedTitles = {
    overview: 'Farm operations', assets: 'Assets &amp; devices', 'robot-connect': 'Robot Connect',
    capabilities: 'Capability &amp; skill registry', missions: 'Missions &amp; tasks',
    observations: 'Sensor observations', evidence: 'Evidence &amp; claims ledger', agents: 'Agent Studio', models: 'Model gateway',
    safety: 'Safety &amp; dispatch inhibit', activity: 'Activity &amp; audit', settings: 'Settings &amp; integrations',
  };
  assert.ok(pages.length >= 10, 'sidebar should expose the established product areas');
  for (const page of pages) {
    assert.ok(expectedTitles[page], `navigation entry ${page} must have an explicitly registered title`);
    const html = renderPage(page, { user: { id: 'supervisor-1', role: 'SUPERVISOR' }, settings: { robot_adapters: [], sensor_adapters: [], model_gateway: {} } });
    assert.match(html, /class="page-title"/);
    assert.ok(html.includes(expectedTitles[page]), `${page} must render its own page title`);
  }
});


test('Sidebar build marker matches the packaged VERSION file', () => {
  const shell = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const version = readFileSync(new URL('../VERSION', import.meta.url), 'utf8').trim();
  assert.ok(version, 'VERSION file must not be empty');
  assert.ok(shell.includes(`${version} · LOCAL`), 'sidebar must show the current application version');
});


test('Model Gateway renders independently configured routes for specialist and planner roles', () => {
  const providers = [
    { id: 'mock', name: 'Deterministic Mock', configured: true, can_configure: false, protocol: 'LOCAL', description: 'Offline test provider' },
    { id: 'openai', name: 'OpenAI', configured: true, can_configure: true, protocol: 'RESPONSES', description: 'Model API' },
  ];
  const roles = ['crop_specialist', 'irrigation_specialist', 'planner', 'dynamic_replanner', 'independent_critic', 'team_coordinator'];
  const html = renderPage('models', {
    user: { role: 'SUPERVISOR' },
    modelStatus: { provider: 'mock', model: 'farmweave-deterministic-mock', configured: true },
    modelProviderCatalog: { providers, routes: { default: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' }, agents: { provider_id: 'mock', model_id: 'farmweave-deterministic-mock' } } },
    modelUsage: { totals: {}, by_provider: [], recent: [] },
    modelAgentRoutes: roles.map((role_key) => ({ role_key, role_name: role_key, provider_id: 'mock', model_id: 'farmweave-deterministic-mock', configured: true, inherited_from_agents_route: true })),
    modelAgentRouteDrafts: {}, modelRouteDrafts: {}, modelProviderModels: {}, observations: [],
  });
  assert.match(html, /Per-agent model routes/);
  assert.match(html, /data-agent-route-provider="crop_specialist"/);
  assert.match(html, /data-agent-route-provider="planner"/);
  assert.match(html, /data-agent-route-provider="dynamic_replanner"/);
  assert.match(html, /Shared route/);
});

test('team run confirmation strings explain model planning, bounded replan and model-call ceiling in three languages', () => {
  globalThis.document = { documentElement: { lang: 'en', dir: 'ltr', dataset: {} } };
  globalThis.localStorage = { setItem() {} };
  const keys = ['teamRunModelPlannerAvailable', 'teamRunPlannerFallback', 'teamRunReplanLimit', 'teamRunModelCallCeiling', 'teamRunParallelism', 'teamRunAgentModelsDisabled', 'teamRunDynamicPlanningDisabled', 'teamRunReplanningDisabled'];
  for (const locale of ['en', 'zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) assert.notEqual(t(key), key, `${locale}:${key}`);
  }
  setLanguage('en');
});

test('Evidence ledger renders source, claim, and conflict review surfaces for supervisors', () => {
  const html = renderPage('evidence', {
    user: { id: 'supervisor-1', role: 'SUPERVISOR' },
    evidenceLedger: {
      sources: [{ id: 'src-1', title: 'Calibration sheet', source_type: 'EXTERNAL_DOCUMENT', evidence_class: 'DOCUMENTARY', sha256: 'a'.repeat(64), review_status: 'UNREVIEWED', created_at: '2026-12-18T00:00:00Z' }],
      claims: [{ id: 'clm-1', subject: 'Field A', predicate: 'soil moisture', value_text: '0.22', unit: 'fraction', context: 'Field A / sample 1', review_status: 'UNREVIEWED', sources: [{ title: 'Calibration sheet' }] }],
      conflicts: [{ id: 'cf-1', subject: 'Field A', predicate: 'soil moisture', value_a: '0.22', value_b: '0.31', unit_a: 'fraction', unit_b: 'fraction', conflict_type: 'VALUE_DISAGREEMENT', status: 'OPEN' }],
    },
  });
  assert.match(html, /id="evidenceSourceForm"/);
  assert.match(html, /id="evidenceClaimForm"/);
  assert.match(html, /Calibration sheet/);
  assert.match(html, /Field A/);
  assert.match(html, /data-action="review-evidence-source"/);
  assert.match(html, /data-action="review-claim"/);
  assert.match(html, /data-action="resolve-claim-conflict"/);
  assert.match(html, /A hash proves snapshot integrity, not truth/);
});

test('Guest evidence ledger restricts evidence classes and exposes no human review actions', () => {
  const html = renderPage('evidence', {
    user: { id: 'demo-1', role: 'DEMO' },
    evidenceLedger: {
      sources: [{ id: 'src-1', title: 'User note', source_type: 'OPERATOR_NOTE', evidence_class: 'USER_PROVIDED', sha256: 'b'.repeat(64), review_status: 'UNREVIEWED', created_at: '2026-12-18T00:00:00Z' }],
      claims: [], conflicts: [],
    },
  });
  assert.match(html, /id="evidenceSourceForm"/);
  assert.doesNotMatch(html, /<option>PHYSICAL_REPORTED<\/option>/);
  assert.doesNotMatch(html, /data-action="review-evidence-source"/);
  assert.doesNotMatch(html, /data-action="review-claim"/);
  assert.doesNotMatch(html, /data-action="resolve-claim-conflict"/);
});

test('Evidence ledger core terms are translated in English, Simplified Chinese and Arabic', () => {
  const keys = ['evidenceTitle', 'evidenceBoundary', 'sourceReviewNote', 'claimReviewNote', 'saveSource', 'saveClaim', 'reviewReasonRequired'];
  setLanguage('en');
  const english = Object.fromEntries(keys.map((key) => [key, t(key)]));
  for (const locale of ['zh-CN', 'ar']) {
    setLanguage(locale);
    for (const key of keys) {
      assert.notEqual(t(key), key, `${locale} is missing ${key}`);
      assert.notEqual(t(key), english[key], `${locale} fell back to English for ${key}`);
    }
  }
  setLanguage('en');
});


test("OpenRouter API root guidance is included in the model gateway in all three UI languages", () => {
  const i18n = readFileSync(new URL("../web/js/i18n.js", import.meta.url), "utf8");
  assert.match(i18n, /modelBaseUrlHelp/);
  assert.match(i18n, /https:\/\/openrouter\.ai\/api\/v1/);
  assert.match(i18n, /完整 OpenRouter 端点会自动规范化/);
  assert.match(i18n, /完整 OpenRouter 端点 URLs? are normalized automatically|Full OpenRouter endpoint URLs are normalized automatically/);
});
