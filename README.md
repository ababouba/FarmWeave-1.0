# FarmWeave — Field Intelligence & Orchestration

**Baseline:** `v0.17.2a1` · **License:** Apache-2.0 · **Status:** experimental local R&D release

FarmWeave is a vendor-neutral, human-governed software foundation for coordinating heterogeneous smart-farm assets, sensor observations, model providers and bounded multi-agent workflows. It provides a local operator workspace, a mission/evidence state model, integration contracts and explicit policy boundaries.

> **This is not a field-ready agricultural control system.** The bundled device path is simulated. This baseline does not include a validated physical robot driver, a calibrated physical sensor deployment, a safety-rated controller, or field validation. Never treat model output as a verified agronomic instruction or a device command.

## What is included in this baseline

- **Local operator workspace:** HTML, CSS and vanilla JavaScript served by a Python WSGI application.
- **Local identity and roles:** first-run Supervisor setup, Operator/Supervisor role checks, session and CSRF protections, plus a restricted simulator-only guest mode.
- **Farm and asset state:** SQLite-backed records for assets, observations, missions, commands, integrations and audit events.
- **Sensor and robot boundaries:** versioned JSON contracts, candidate registries, simulator adapters, ingress validation and adapter-conformance checks. These contracts are not physical drivers.
- **Bounded multi-agent workflow:** fixed role catalogue, specialist orchestration, bounded planning/re-planning, persisted run/step/event traces and role-specific model routing.
- **Agent Studio:** advisory chat, team-run inspection, model/provider attribution and explicit separation between model suggestions and deterministic policy.
- **Model Gateway:** 22 configured provider entries across native and OpenAI-compatible APIs, local Mock and Ollama. Provider support is model- and endpoint-specific; see the compatibility matrix.
- **Evidence & Claims Ledger:** source snapshots, SHA-256 integrity fingerprints, structured claims, supporting-source links and supervisor review/disposition workflows.
- **Mission governance:** preflight checks, command receipts, reconciliation, deadlines, a software dispatch inhibit and human approval boundaries.
- **Local operations:** backups, integrity checks, diagnostics, Windows launch helpers and a simulator verification script.

## Architecture at a glance

| Area | Baseline implementation |
|---|---|
| Application style | Modular monolith |
| Backend | Python 3.10+ standard-library WSGI |
| Persistence | SQLite with versioned migrations |
| Frontend | HTML5, CSS3, vanilla JavaScript modules |
| Model access | Provider-specific adapters behind Model Gateway |
| Agent runtime | Bounded in-process orchestration and role-scoped read-only tools |
| Device runtime | Explicit adapter contracts with a reference simulator |
| Default network binding | `127.0.0.1` only |

The optional external advisory-agent connector is part of the FarmWeave codebase, but its remote service is not included in this repository. It is disabled by default and its output is treated as untrusted advisory input.

## Quick start

### Requirements

- Python 3.10 or newer.
- A modern browser.
- Windows: Python Launcher (`py`) is convenient but not mandatory.
- Optional on non-Windows systems: `cryptography` for encrypted provider-key storage. Windows uses the current user's DPAPI protection.
- Optional: a configured model-provider account if you want real model inference. The application starts in deterministic Mock mode without a provider key.

### Windows

1. Download and extract the repository.
2. Open the `FarmWeave` directory.
3. Double-click `start_windows.bat`.
4. Open `http://127.0.0.1:8765` if the browser does not open automatically.
5. On first run, create a local username and password. The first account becomes `SUPERVISOR`.

### Linux / macOS

```bash
cd FarmWeave
chmod +x start_unix.sh
./start_unix.sh
```

Then open `http://127.0.0.1:8765`.

### Optional encrypted provider-key storage on non-Windows systems

```bash
python3 -m pip install 'cryptography>=42.0'
```

Do not commit `.env`, provider keys, vault files, database files, uploaded attachments or local backups. Prefer entering provider credentials through the Supervisor-only Model Gateway UI. The `.env.example` file contains placeholders only.

## First model-provider setup

1. Sign in as `SUPERVISOR`.
2. Open **Model Gateway** and configure a provider using its API root, credential and model ID.
3. Run model discovery if the provider exposes a supported model-list endpoint. Discovery is not an inference test.
4. Run the synthetic inference activation action. It sends a small synthetic prompt and requires a non-empty response before activating the `default` and `chat` routes.
5. If you intend to run model-backed multi-agent reviews, explicitly enable that separate option during activation. Chat activation alone does not enable team model calls.
6. Review per-role overrides. A specialist with an explicit override does not automatically inherit the shared Agents route.

Synthetic inference may be billable and is subject to the provider's terms, account limits and model availability. Unit tests do not use a real provider key and do not prove external service availability.

## Run checks

From the repository root:

```bash
# Python unit tests (standard library unittest)
python -m unittest discover -s tests -p 'test_*.py' -v

# Frontend smoke tests (Node.js built-in test runner)
node --test tests/frontend-smoke.mjs

# Python syntax/bytecode compilation
python -m compileall -q app run.py

# Isolated local guest/demo workflow over HTTP
python tools/verify_local_demo.py

# First Supervisor setup and RBAC smoke test
python tools/verify_first_supervisor_setup.py

# Local installation diagnostics
python run.py --doctor
```

Release-baseline verification recorded 361 Python tests plus 89 subtests and 80 JavaScript frontend smoke tests. See [the v0.17.2a1 test report](docs/operations/TEST_REPORT_v0.17.2a1_AR.md) for the exact scope and unverified items. Re-run the checks on your target OS and Python version before relying on the software.

## Safety, privacy and operational boundaries

- The server refuses non-loopback binding in this baseline. Do not expose it directly to a farm LAN or the public internet.
- Model and external-agent outputs are untrusted advisory data. They do not approve missions, grant permissions, dispatch devices or actuate equipment.
- The built-in sensor and robot assets are simulated. External ingress records are not proof of physical identity, calibration or connectivity.
- The software dispatch inhibit blocks new local command reservations. It is **not** a physical emergency stop, safety PLC or device watchdog.
- No validated physical robot/sensor driver or hardware-in-the-loop test is included.
- The local account system is not enterprise IAM. A remote deployment would require a separate security architecture, TLS, device identity, network segmentation, monitoring and site-specific review.
- Provider metadata discovery, synthetic inference, model output quality and farm suitability are separate questions.
- The OpenRouter free Nemotron endpoint's data handling should be reviewed before sending any confidential farm information. Use synthetic or redacted content during evaluation.

Read [SECURITY.md](SECURITY.md), [the safety architecture](docs/architecture/SAFETY_SECURITY_AR.md), and [the MVP acceptance matrix](docs/operations/MVP_ACCEPTANCE_MATRIX_AR.md) before connecting external services or equipment.

## Documentation map

- [Architecture overview and connect fabric](docs/architecture/CONNECT_FABRIC_AR.md)
- [Multi-agent orchestration](docs/architecture/MULTI_AGENT_ORCHESTRATION_AR.md)
- [Safety and security architecture](docs/architecture/SAFETY_SECURITY_AR.md)
- [Provider compatibility matrix](docs/PROVIDER_COMPATIBILITY_MATRIX_2026-12-18.md)
- [Model activation guide](docs/operations/MODEL_ACTIVATION_GUIDE_v0.17.2a1_AR.md)
- [Multi-agent orchestration guide](docs/operations/AGENT_ORCHESTRATION_v0.15.0_AR.md)
- [Evidence ledger design](docs/architecture/EVIDENCE_LEDGER_v0.16.1_RECOVERY_AR.md)
- [Backup and restore runbook](docs/runbooks/BACKUP_RESTORE_AR.md)
- [Release notes](RELEASE_NOTES.md)

## Version and release status

This repository is prepared as the **FarmWeave v0.17.2a1 baseline**. The version is an experimental pre-release; it is not a claim of production readiness or field acceptance. The project status and limitations are frozen to this baseline.

## License

FarmWeave original project code and documentation in this repository are offered under the [Apache License 2.0](LICENSE), subject to the scope and third-party notices in [NOTICE](NOTICE). Dependencies and external services remain subject to their own licenses and terms.
