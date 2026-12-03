# AGENTS.md

<!-- baseline-ci -->
## CI/CD: baseline only (action needed)

This repo currently runs only a generated baseline CI workflow (`.github/workflows/ci.yml`). It covers: Python 3.12. It installs dependencies, checks that the code builds or compiles, and runs any tests it can find. It exists so Renovate and Aikido dependency PRs get a minimum safety check before they auto-merge.

**The next time you work in this repo, also build a real CI/CD pipeline for it:**

1. Replace the baseline workflow with checks that fit this project: lint, type checks, unit and integration tests, and any required services or fixtures.
2. If this repo is deployed, add CD following existing stax-ai patterns (GCP Workload Identity, Doppler, `stax-ai/stax-actions`).
3. Keep a final aggregate job whose check is named `ci-result` that fails when any CI job fails. Branch rules and dependency auto-merge depend on that name.
4. Make sure dependency PRs from Renovate and Aikido run the full pipeline without needing production secrets.
5. Remove this section when the real pipeline is in place.
