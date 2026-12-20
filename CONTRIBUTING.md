# Contributing to FarmWeave

Thank you for considering a contribution to the FarmWeave `v0.17.2a1` baseline.

## Before opening a pull request

- Open an issue for significant behavior or architectural changes.
- Keep the modular-monolith boundaries and existing contracts explicit.
- Do not convert simulated status into verified physical status.
- Do not grant models or external agents approval, dispatch or actuation authority.
- Keep secrets out of tests, fixtures, screenshots and logs.
- Update the relevant Arabic/English/Chinese UI strings when changing user-facing behavior.
- Add regression tests for security, authorization, migrations, state transitions and provider payload changes.
- Update documentation and versioned contracts when their behavior changes.

## Local checks

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
node --test tests/frontend-smoke.mjs
python -m compileall -q app run.py
python tools/verify_local_demo.py
python tools/verify_first_supervisor_setup.py
```

## Pull request expectations

Describe the problem, the design choice, affected boundaries, test commands and results, migration impact, security implications and known limitations. For model-provider changes, separate metadata discovery from live inference. For device changes, identify the exact hardware/firmware/protocol and state whether the work is simulator-only, contract-only or physically verified.

## License and provenance

By submitting a contribution, you confirm that you have the right to submit it under Apache-2.0 and that it does not include unlicensed third-party content or secrets. Contributions are subject to the repository's Apache License 2.0 terms; no separate CLA is required by this baseline.
