# Security policy

## Supported baseline

Security reports should identify the affected FarmWeave baseline (`v0.17.2a1`), operating system, Python version and a minimal reproducible description. Do not include secrets, provider keys, personal data, farm-sensitive telemetry or private attachments in public issues.

## Reporting a vulnerability

For a private report, use GitHub's **Report a vulnerability** feature if private vulnerability reporting is enabled for the repository. If it is not enabled, contact the repository owner through a private channel listed on the GitHub profile. Do not publish exploit details before a fix or coordinated disclosure.

## Security boundaries in this baseline

- The local server binds to loopback by default and rejects non-loopback binding.
- Provider credentials are stored server-side; Windows uses DPAPI and other platforms can use AES-GCM when `cryptography` is installed.
- `.env`, database files, encrypted vaults, master keys, backups and user attachments must not be committed.
- Model/external-agent output is untrusted and advisory-only.
- The software dispatch inhibit is not a physical emergency stop or safety-rated control.
- This baseline is not hardened for direct internet or farm-network exposure.

## Safe testing

Use synthetic observations and isolated databases. Do not test dispatch or adapter changes on powered equipment. Do not place long-lived credentials in prompts, browser JavaScript, screenshots or issue reports.
