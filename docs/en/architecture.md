# go2aitest Architecture

go2aitest treats AI-assisted testing as a **verifiable engineering pipeline** rather than a one-shot prompt. Below are the core architectural pillars that prevent AI agents from hallucinating passes, copying expectations from buggy code, or skipping risky execution layers.

---

## 1. Multi-Agent Manager / Worker / Blind-Reviewer Flow

```mermaid
flowchart TD
    M[Manager Agent] -->|Assigns Scope + Specs + Revisions| W[Worker Agent]
    M -->|Sends Raw Specs ONLY — Blind to Worker Output| R[Independent Reviewer Agent]
    W -->|Produces Design / Code Review / Execution Evidence| J[(workflow.json)]
    R -->|Derives Independent Checklist First| R2[Cross-Check Worker Output]
    J --> R2
    R2 -->|Missing Assertions or Unverified Paths| W
    R2 -->|Accepted + SHA-256 Signed| G{Stage Gate: go2aitest gate}
    G -->|ready| D[Deliverables: Report + OPML + Defect Drafts]
    G -->|pending / failed| M
```

### Why Blind Review Matters
When the same LLM session both writes tests and reviews them, confirmation bias dominates. go2aitest enforces structural separation:
1. `workflow_check.py` rejects manifests where `coverage_review.reviewer` matches `designer` (case-insensitive).
2. `qa-workflow` mandates a two-step prompt protocol for the Reviewer: first derive expected behaviors and failure paths from raw requirements/contracts **before** seeing Worker artifacts, then audit Worker coverage and `failure_probe` discriminators.

---

## 2. SHA-256 Design Fingerprinting & Source Anchor Freshness

```mermaid
flowchart LR
    Design[Rules + Risks + 8 Dimensions + Cases Quality + System Context] -->|Canonical JSON| Hash[SHA-256 design_fingerprint]
    Hash -->|Stored in| CR[coverage_review.design_sha256]
    Code[Target Repo Files in repos/] -->|SHA-256 + Line Bounds| Anchor[system_context.anchors]
    Code -->|git rev-parse HEAD| Rev[revisions baseline]
    CR --> Check{workflow_check.py}
    Anchor --> Check
    Rev --> Check
    Check -->|Hash Mismatch| Pending[Demotes to pending — Re-review Required]
```

- **Execution changes don't invalidate design approval**: Running whitebox/API/UI tests updates `review`/`whitebox`/`api`/`ui` statuses and `evidence[]` without altering `design_fingerprint()`.
- **Design or code changes immediately invalidate approval**: Changing any rule, risk, case assertion, `system_context`, or modifying an anchored file in `repos/` (even without a new git commit) causes `workflow_check.py` / `system_context.py` to flag a gap (`pending`).

---

## 3. Evidence Provenance Matrix (`kind` × `method` × `stage`)

`workflow_check.py` prevents low-tier evidence from masquerading as high-tier verification:

| Stage | Allowed `kind` | Required `method` Anchor | Blocked / Invalid Masquerade |
|---|---|---|---|
| `review` | `review` | N/A | Cannot claim execution |
| `whitebox` | `execution` | `unit` / `mock` / `sql` / etc. | Code reading (`review`) cannot pass whitebox |
| `api` (standard) | `execution` or `real` | At least one `api`, `integration`, or `third_party` | Pure `sql` or `unit` alone fails `api` stage |
| `api` (`external` scenario) | `real` only | `api` or `third_party` | `mock` or `execution` cannot pass `external` |
| `ui` | `execution` or `real` | At least one `ui` | `api` or `sql` alone cannot pass `ui` stage |

Additionally, if `revisions` or `system_context.anchors` contain a frontend surface (e.g., `frontend`, `*_fe`, `.vue`, `.tsx`, `.jsx`), `deliver` requires at least one UI-verified case.

---

## 4. Mutation-Based QA Evaluation (`evals/`)

Traditional benchmarks count lines or check syntax. go2aitest measures **bug-catching power**:
1. Candidate test designs (JSON only — no executable code from the candidate) are scored first against an independent oracle (`engine.evaluate(batches)`).
2. Any test case with an incorrect expected value receives **zero** mutation credit.
3. Valid cases are executed against deliberately mutated implementations (`zero_rejected`, `stale_overwrite`, `tenant_collision`, `partial_commit`, `snapshot_as_delta`, `equal_version_overwrite`) to compute the true **Mutant Kill Rate**.

---

## 5. Browser Turbo Pipeline

```text
Agent ──▶ turbo-tree.js (1-2 KB interactive tree)
      ──▶ turbo-act.js --actions '[...]' --sniff (batched form + XHR capture)
      ──▶ turbo-mock.js (in-browser response rewriting for hard-to-seed edge cases)
      ──▶ turbo-shot-elegant.py (2px red box + human label + viewport bounds check)
      ──▶ turbo-run.js / lifecycle.js (PID+startTime scoped tab cleanup & idle reaper)
```

---

## 6. Adapter Extension Model

go2aitest keeps core workflow verification, source indexing, report/defect linting, and browser execution 100% vendor-neutral. Team-specific tools (DB read-only CLIs, log search CLIs, PRD doc readers, issue trackers, domain SOP skills) plug in cleanly via thin adapter skills and configuration documented in [`adapters.md`](adapters.md).
