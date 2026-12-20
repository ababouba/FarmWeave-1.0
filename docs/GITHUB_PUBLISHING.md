# Publish FarmWeave v0.17.2a1 to GitHub

This guide publishes **FarmWeave only**. The archive contains no companion platform repository.

## Before publishing

1. Confirm that you own or are authorized to redistribute the original code, documents and included SVG marks.
2. Review `NOTICE`, `LICENSE`, `DEPENDENCIES.md` and all remaining third-party references. Dependencies and external services are not relicensed by this repository's Apache license.
3. Confirm the repository contains no `.env`, real API keys, vault files, SQLite databases, private attachments, backups or local account credentials.
4. Review the final staged file list before the first push.

## Create the repository

Suggested repository name: `FarmWeave`. Suggested description and topics are in `GITHUB_REPOSITORY_METADATA.md`.

Create an empty GitHub repository. Do not initialize it with a second README, license or `.gitignore`, because these are already present here.

## Initialize and push

Run these commands from the extracted FarmWeave repository root after replacing `<OWNER>` with your GitHub account or organization:

```bash
git init
git branch -M main
git add .
git status --short
# Inspect the staged file list. Stop if any local data or secret appears.
git diff --cached --name-only
git commit -m "Release FarmWeave v0.17.2a1 baseline"
git remote add origin https://github.com/<OWNER>/FarmWeave.git
git push -u origin main
```

## Publish the baseline release

Create a GitHub release using:

- Tag: `v0.17.2a1`
- Title: `FarmWeave v0.17.2a1 — Experimental baseline`
- Mark as a pre-release.
- Paste the contents of `RELEASE_NOTES.md`.

## CI

The included GitHub Actions workflow runs the Python unit tests and JavaScript frontend smoke tests on supported CI runners. A green CI run is not a substitute for provider-account, hardware-in-the-loop, agricultural or field validation.
