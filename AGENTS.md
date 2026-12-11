# go2aitest Workspace Entry (`AGENTS.md`)

> **Single Active Language Pack Rule**: This file activates **`docs/en/`** as the sole runtime guidance pack. Never load both `docs/en/` and `docs/zh/` into the same context window. Chinese-first teams can copy [`docs/zh/AGENTS.zh-CN.md`](docs/zh/AGENTS.zh-CN.md) over this file to switch the active pack to `docs/zh/`.
> Note: Built-in `skills/` and `report_lint.py` / `defect_lint.py` structural linters validate Chinese report/defect headings by default; review [`docs/en/quality-spec.md`](docs/en/quality-spec.md) §8–9 for those required section markers.

This workspace is **go2aitest** — an evidence-driven AI QA engineering framework. Target codebases are mounted read-only under `repos/`. Read this file first to route tasks and enforce redlines.

## 0. Document Ownership & Reading Protocol

| File | Responsibility | When to Read |
|---|---|---|
| `AGENTS.md` (this file) | Task routing, directory layout, redlines & active pack lock | Every session start |
| [`docs/en/quality-spec.md`](docs/en/quality-spec.md) | Universal quality principles, evidence provenance & delivery gates | Design / Execution / Delivery |
| [`docs/en/cli-guide.md`](docs/en/cli-guide.md) | Unified CLI (`tools/go2aitest.py`), `atlas`, `browser-turbo` & `eval` | When operating tools |
| [`skills/README.md`](skills/README.md) | Modular phase & guardrail SOP index | Route via §1 below |

`CLAUDE.md` points strictly to this file without duplicating rules. Permissions follow `AGENTS.md`, quality criteria follow `docs/en/quality-spec.md`, and stage ordering follows `qa-workflow`. Explicit user authorization takes precedence; never expand scope beyond authorized operations.

### AI-Native Initialization & Onboarding

When a user starts by sharing repository URLs, an access token, or requirement links/files:
- **Target Repositories**: Inspect `repos/`, existing SSH/`gh auth`, and OS credential helpers first. Store any user-supplied read-only token strictly via the OS credential helper or gitignored `.env` (`auth_env`), write clean repository entries into `config/repos.local.json` (see `config/repos.example.json`), and run `./scripts/sync-repos.sh`. Keep plaintext credentials out of `config/repos.local.json`, `.git/config`, and logs. Full steps: [`docs/en/adapters.md`](docs/en/adapters.md) §4.
- **Requirement / PRD Intake**: Accept local files, in-repo specs/`gh issue view`, online doc MCPs/CLIs (checking embedded images, strikethrough rules, and comments), or one-line requests via [`prd-review.md`](skills/qa-test-design/references/prd-review.md). Full matrix: [`docs/en/adapters.md`](docs/en/adapters.md) §3.

## 1. Task Routing

| Task Type | Entry Skill / Doc |
|---|---|
| Project initialization & onboarding (`init` / `setup` / `初始化`) | [`qa-init`](skills/qa-init/SKILL.md) + [`adapters.md`](docs/en/adapters.md) |
| New feature testing, regression, multi-agent orchestration | [`qa-workflow`](skills/qa-workflow/SKILL.md) + [`quality-spec.md`](docs/en/quality-spec.md) |
| Requirement analysis & short PRD review | [`prd-review.md`](skills/qa-test-design/references/prd-review.md) · [`qa-test-design`](skills/qa-test-design/SKILL.md) |
| System flow tracing & SHA-256 impact analysis | [`qa-system-understanding`](skills/qa-system-understanding/SKILL.md) + `tools/go2aitest.py atlas` |
| Spec-driven QA code review | [`qa-code-review`](skills/qa-code-review/SKILL.md) |
| Whitebox execution & offline replay | [`qa-whitebox`](skills/qa-whitebox/SKILL.md) |
| API, DB/MQ & integration boundary testing | [`qa-api-test`](skills/qa-api-test/SKILL.md) |
| Browser UI testing & `turbo-mock` | [`qa-ui-test`](skills/qa-ui-test/SKILL.md) + [`browser-turbo`](skills/browser-turbo/SKILL.md) |
| Production incident 5-step triage | [`online-issue-triage`](skills/online-issue-triage/SKILL.md) |
| Cross-domain bug patterns & evidence rules | [`test-guardrails`](skills/test-guardrails/SKILL.md) |
| Structured test case & OPML mind-map export | [`qa-case-export`](skills/qa-case-export/SKILL.md) |
| Dual-layer defect authoring & linting | [`defect-filing`](skills/defect-filing/SKILL.md) + `tools/go2aitest.py defect-lint` |
| Mutation-based AI QA evaluation | [`evals/README.md`](evals/README.md) + `tools/go2aitest.py eval` |
| Team CLI / tracker adapters | [`docs/en/adapters.md`](docs/en/adapters.md) |

Select high-risk patterns from `test-guardrails` according to round risks. Routine single queries or framework maintenance do not require running the full acceptance workflow.

## 2. Multi-Agent Collaboration

The primary agent acts as **Manager**, dispatching **Worker** and **Blind Reviewer** subagents per [`qa-workflow`](skills/qa-workflow/SKILL.md#主控worker与reviewer):
1. **Blind Review**: Reviewer derives expected checks from raw specs in an independent context *before* reading Worker artifacts. Same-agent self-approval is rejected.
2. **Rework Closure**: Gaps are closed only by the original Reviewer after real execution or re-verification.
3. **Local Manifest**: Track round state in gitignored `tests/workflows/<feature>/workflow.json` using `schema_version: 2` and `system_context`.
4. **Deliverables Naming**: `deliverables/requirements/<feature>-需求分析.md`, `deliverables/tech_analysis/<feature>-技术方案分析.md`, `deliverables/test_case/<feature>-测试用例.md` (with optional `.opml` mind-map export), `deliverables/reports/<feature>-测试报告.md`. (`tests/workflows/<feature>/workflow.json` remains the AI execution and gate source of truth.)

## 3. Directory Ownership

| Directory | Allowed Contents & Constraints |
|---|---|
| `docs/` | Language-separated specs, CLI manuals, architecture & adapter guides (`docs/en/` & `docs/zh/`) |
| `tools/`, `scripts/` | Unified CLI, stage gates, bootstrap & lint scripts; no one-off debug scripts or credentials |
| `skills/` | Reusable QA methodology SOPs & automation skills; register new skills in `skills/README.md` |
| `evals/` | Independent contracts & mutation benchmark suites |
| `examples/` | Sanitized runnable workflow examples & custom skill templates |
| `repos/` | Strictly read-only target repositories (gitignored); never leave build/test artifacts |
| `deliverables/` | Formal outputs (`requirements/`, `tech_analysis/`, `test_case/*.md` & optional `.opml`, `reports/*.md`) |
| `tests/` | Framework unit tests & synthetic fixtures; `tests/workflows/` holds per-round manifests (gitignored) |

Put ephemeral probe scripts, packet captures, and intermediate files in OS `/tmp/` or gitignored `.tmp/`, and **delete them immediately when finished**.

## 4. Ten Core Engineering Redlines

1. **Independent Expectations First**: Derive expected outcomes from specs and official contracts, never by copying current code behavior or legacy unit tests.
2. **No Self-Referential Proof**: Never validate code using its own constants, comments, or mirrored test copies; anchor conclusions to external ground truth.
3. **Read-Only `repos/`**: Never `checkout`, `reset`, or pollute target repositories; run whitebox builds in isolated temporary copies and verify clean working trees afterward.
4. **Honest Evidence Provenance**: Keep code reading, `turbo-mock`, unit tests, API calls, UI clicks, and real external receipts strictly separated.
5. **Source-Anchored UI Testing**: Read frontend routes/components before browser actions; preserve native viewport (`defaultViewport: null`); verify persistence and reap browser sessions on finish.
6. **Version Alignment**: Align branches, commits, and deployed builds before test execution and record baselines in the report header.
7. **Environment & Data Isolation**: Never read or write production databases during feature/regression testing; snapshot and restore any mutated test fixtures.
8. **External Call Protection**: Never trigger third-party outbound calls without explicit authorization; prefer historical captures or browser-side mocking.
9. **Anti-Flooding Guardrails**: Keep test concurrency small and list/export queries narrowly bounded; abort and file performance defects on slow queries.
10. **Git Authorization**: Never run `git commit` or `git push` without explicit user instruction; never commit tokens, credentials, or sensitive payloads.

## 5. Guardrail Evolution & Reporting Style

- **Guardrail Evolution**: Distill verified root causes into executable lint rules, guardrail entries, or regression unit tests rather than bloating high-level prompts.
- **Reporting Style**: Lead with conclusions backed by concrete entities, numbers, rules, and evidence; mark inferences explicitly as unverified, use tables for field/amount comparisons, and keep prose direct without filler fluff.
