# go2aitest Quality & Acceptance Specification

This document is the single source of truth for go2aitest's universal quality criteria. See [`AGENTS.md`](../../AGENTS.md) for permissions and directory ownership, [`qa-workflow`](../../skills/qa-workflow/SKILL.md) for phase orchestration, and [`cli-guide.md`](cli-guide.md) for CLI usage.

## 1. Requirement Confirmation

Inspect existing requirement documents, review comments, branch baselines, and environment configurations first. Collect missing owners, environments, versions, and ambiguous rules in a single concise list without re-asking information already provided. Unresolved critical requirements must never be assumed as passing conditions; continue non-blocked work while keeping gaps explicit. Test data creation and restoration must follow `AGENTS.md` §4 (dedicated keys, pre-change snapshots, post-test restoration and verification).

## 2. Core Principles

1. **Independent Expectations First**: Derive rules from the requirement specification, official API contracts, and confirmed constraints—recording source/version, preconditions, actions, and expected outcomes. Source code, comments, legacy unit tests, and current DB rows describe *implementation*, not *correctness*. Conflicts or missing definitions stay `unresolved`.
2. **Design from Failure Consequences**: Consider high-impact failures first (dropped orders, miscalculated amounts, privilege escalation, duplicate side effects, failed recovery), then pick minimal triggering fixtures. Each case explains via `failure_probe` which wrong implementation it catches and which assertion fails—never measure quality by case count or document length.
3. **Decidable Assertions**: Specify exact preconditions, entry points, inputs, sequence, target fields/outputs, operators, expected values, and observation methods. Success checks downstream persistence/side effects; failure checks error semantics and zero unwanted side effects. Async wait timeouts must have business justification rather than infinite polling.
4. **Explainable Coverage**: Assess all 8 dimensions (`normal`, `boundary`, `negative`, `lifecycle`, `timing`, `isolation`, `downstream`, `capacity`) explicitly with applicability reasons. Verify finite sets exhaustively; use equivalence partitioning, boundary values, decision tables, state transitions, and constrained combinations for large spaces. Never promise exhaustive discovery of unknown defects on pass one.
5. **Bounded Evidence Provenance**: Record `review`, whitebox (`execution/unit`), mock (`execution/mock`), API (`api`/`integration`), UI (`ui`), and real external receipts (`real/third_party`) separately. Lower tiers must never masquerade as higher tiers.
6. **Re-Verify on Change**: Any change to requirements, code, configuration, or test cases requires re-evaluating affected rules, coverage, and evidence. Modifying design fields invalidates `design_sha256` and mandates a fresh independent review.
7. **Empirically Validated Improvements**: Judge framework improvements by blind-review findings, mutation benchmark scores, historical leak replays, and execution cost—never by rule count or prompt length.

## 3. Pre-Test Three Checks

- Align branch, commit HEAD, working tree state, and deployed build version across target repositories.
- Inspect baseline configuration, switches, and seed data in the target environment to separate config gaps from functional defects.
- Maintain a `Clause → Rule → Scenario → Case` traceability map; applicable clauses without test cases block test execution.

## 4. Staged Handoff & Multi-Agent Review

The Manager dispatches Workers and an independent Reviewer per `qa-workflow`. Deliverables require blind review before dependent stages proceed, and rework must be closed by the original Reviewer. Passing machine gates proves structural completeness, not business correctness.

### 4.1 Requirement & System Analysis
Read the full requirement body, embedded screenshots, table styles (check strikethroughs for deprecated rules), and existing comments. Use [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) to draft plain-language clarification questions before implementation. Trace real entry points, shared services, tables, queues, and consumers via [`qa-system-understanding`](../../skills/qa-system-understanding/SKILL.md), and merge early Code Review findings before finalizing test cases.

### 4.2 Test Design & Independent Coverage Review
Follow `qa-test-design`: rules → failure consequences → business model → applicability matrix → structured assertions → counterexample review. Proactively cover single/batch actions, imports/exports, scheduled jobs, retries, reverse recovery, and configuration entry points. The Reviewer derives expected behaviors from raw specs *before* reading Worker artifacts. Self-reviews must be marked honestly while keeping independent coverage review `pending`.

### 4.3 Risk & Regression Scope
Combine requirement-driven coverage with baseline code diffs. Both missing requirement implementations and unintended behavioral changes to legacy callers enter review scope. Adjust verification depth according to business impact and likelihood.

### 4.4 Read-Only Target Repositories
Keep `repos/` strictly read-only. Inspect historical versions via read-only `git show` / `git diff`; use isolated temporary copies for whitebox builds and restore clean working trees afterward.

### 4.5 Code Review, Whitebox & Risk-Driven Execution
Use Schema v2 (`design` + `system_context`). Low-risk trivial changes may skip dedicated whitebox execution with an explicit justification after Code Review, whereas state transitions, financial/inventory/permission logic, and external writes must never skip. Register environment blocks honestly as `blocked` rather than `skipped`.

### 4.6 Defect Filing & Attribution
Follow §8 and `defect-filing`. Distinguish newly introduced regressions from legacy defects; document withdrawn issues in both tracker comments and test reports.

## 5. Source Reading Discipline

Never claim "the spec didn't say" without searching the full document, embedded images, tables, and comment threads. Record conflicts explicitly for stakeholder confirmation instead of silently picking one interpretation.

## 5.5 Data & Regression Strategy

1. Collect evidence strictly inside authorized test environments; never access production during feature/regression testing.
2. Prefer browser-side response rewriting (`turbo-mock`) for hard-to-seed frontend edge branches, followed by dedicated synthetic fixtures; snapshot existing records before edits and restore afterward.
3. Mock evidence proves behavior within the mocked boundary only; backend persistence and external contracts require real boundary checks.
4. Schedule time-boxed exploratory testing for unfamiliar interactions and cover concurrency/isolation/capacity by risk.
5. Regression reports must include a **Regression Scope Rationale** explaining what was tested, why, and what remains out of scope.

## 6. Browser UI Testing Discipline

Anchor selectors by reading frontend source code first. Run `browser-turbo` with native viewport (`defaultViewport: null`), verify real user clicks, payloads, error messages, and post-refresh persistence, and verify target environment build versions before regression runs.

## 7. Evidence & Verdict Rules

Every verdict pairs an independent expectation with reproducible values, commands, or steps—recording version, environment, timestamp, and entity IDs. Cross-verify parsing/rendering conclusions with at least two independent tools. Never mark overall acceptance as passed when applicable items are failed, blocked, or unexecuted.

### 7.1 Full-Field External Contract Audit
For external integrations, audit every Path/Query/Header/Body field (including optional/conditional fields) against official docs and verify every target DDL column and JSON extension key, delivering explicit field counts (`total / verified / pending / diff`).

## 8. Dual-Layer Defect Standards

Validate every draft with `tools/go2aitest.py defect-lint validate-draft`:
- **8.1 Attribution**: Tag business impact with `[需求 §x]` / `[实测复现]` / `[推断待确认]`.
- **8.2 Dispatch**: Manager deduplicates and files defects with clear component ownership (`fe`/`server`/`ios`/`android`/`general`).
- **8.3 Dual-Layer Template**: Split strictly into `### 业务描述` (plain-language symptoms, impact, expected behavior, annotated screenshots for stakeholders) and `### 技术分析` (root cause, code location, repro steps, service logs, fix suggestion, ownership for engineers).
- **8.4 Annotated Screenshots**: Use crisp `#e60012` bounding boxes + human-readable labels (no CSS selectors drawn onto screenshots) and redact credentials.

## 9. Delivery Iron Rules

- Test reports must include: Header (spec link, environment, date, test cases, repo branches & HEAD commits), Overall Conclusion, Clause → Coverage Matrix, Evidence Levels, Defect Table (matching conclusion counts), and Unverified Scope with trigger conditions.
- Regression reports must include issue tracker links, final statuses, and Regression Scope Rationale.
- Run `python3 tools/go2aitest.py gate --stage deliver ...` before delivery. Accurate "Failed / Blocked" reports are valid deliverables—never delete failing cases to force exit code `0`.
- Keep prose direct and factual, free of filler jargon or excessive formatting noise.
- Keep per-round `workflow.json` and ephemeral `.tmp/` artifacts gitignored; archive only sanitized deliverables and reusable assets.

## 10. Continuous Guardrail Evolution

Turn verified root causes into executable lint rules, guardrail checks, or regression unit tests rather than bloating high-level prompts.
