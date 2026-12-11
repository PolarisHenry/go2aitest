# Contributing to go2aitest

Thank you for contributing to **go2aitest**! Contributions of new Skills, Guardrail patterns, Mutation Eval Suites, Adapters, and Bug Fixes are warmly welcomed.

## Ways to Contribute

1. **New Guardrail Patterns (`skills/test-guardrails/`)**: Distill real engineering bugs into reproducible detection steps, code-review checks, and minimal synthetic counterexamples.
2. **New Mutation Evaluation Suites (`evals/<suite>/`)**: Add domain benchmarks (e.g., state-machine transitions, currency rounding, RBAC isolation, webhook idempotency) with an independent `spec.md`, `engine.py`, `baseline-design.json`, and unit tests.
3. **New Skills & Adapters (`skills/`, `docs/en/adapters.md`, `docs/zh/adapters.md`)**: Share reusable QA workflows (e.g., GraphQL contract testing, Playwright/`browser-turbo` recipes, GitHub/Jira/Linear defect integrations).
4. **Tooling & Test Improvements (`tools/`, `tests/`)**: Keep Python scripts compatible with **Python 3.9+** and zero external runtime dependencies for core checks.

## Contribution Rules

1. **Zero Leakage**: Never commit company-proprietary names, internal hostnames, credentials, real customer data, or internal ticket IDs. Use clean synthetic examples.
2. **Empirical Verification**: Every code or rule change must include automated unit tests and pass the full audit before opening a PR:
   ```bash
   make audit
   ```
3. **Code Style**:
   - Python: standard library only for `tools/qa-checks/` and `tools/go2aitest.py`; maintain Python 3.9 compatibility.
   - Node.js (`skills/browser-turbo`): ESM (`src/`, `bin/*.js`) or CJS (`bin/*.cjs`) with clean `node --check`.
   - Skills: follow `examples/custom-skill-template/SKILL.md` (`定位 → 前置契约 → 标准流程 → 踩过的坑 → 交付自检`).
