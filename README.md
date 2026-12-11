<div align="center">

<a href="#how-it-works"><img src="docs/assets/cover.png" width="100%" alt="go2aitest — Evidence-driven AI QA Engineering Framework"></a>

# go2aitest

**Vibe coding ships fast. `go2aitest` makes AI test with engineering rigor — independent oracles, multi-agent blind review, and verifiable evidence gates.**

<p>🇨🇳 中文用户请看 <a href="README.zh-CN.md">简体中文文档</a> · <a href="#how-it-works">How It Works</a> · <a href="#five-core-pillars">Core Pillars</a> · <a href="#quickstart">Quickstart</a> · <a href="#skills-catalog">13 Skills</a> · <a href="docs/en/architecture.md">Architecture</a></p>

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Node.js 18+](https://img.shields.io/badge/node-18%2B-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Zero Dependencies](https://img.shields.io/badge/core-zero%20python%20deps-10B981)](#quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

</div>

> [!IMPORTANT]
> **Built for AI Coding Agents** — Works out of the box with **Claude Code, Gemini CLI, Cursor, and Codex**.
> **Bilingual Docs, Single Active Runtime Pack**: Full manuals live cleanly in [`docs/en/`](docs/en/architecture.md) and [`docs/zh/`](docs/zh/architecture.md), while AI agents load **only one** active pack per session to avoid context bloat. Root [`AGENTS.md`](AGENTS.md) is written in English and activates `docs/en/` by default; Chinese-first teams can copy [`docs/zh/AGENTS.zh-CN.md`](docs/zh/AGENTS.zh-CN.md) over `AGENTS.md` to switch.

---

## How it works

1. **One-word workspace init (`init`).** Tell your AI assistant `"init"` (or `"初始化"`): [`qa-init`](skills/qa-init/SKILL.md) runs bootstrap checks, lets you symlink local repos or safely sync remote URLs + read-only tokens via `./scripts/sync-repos.sh`, and wires your PRD source (see [`docs/en/adapters.md`](docs/en/adapters.md)).
2. **Tell your AI agent in one sentence.** The agent reads [`AGENTS.md`](AGENTS.md), runs `qa-workflow`, dispatches a **Worker** and a **Blind Reviewer**, and records every rule, risk, and proof in a verifiable manifest.
3. **Pass the machine gates.** `tools/go2aitest.py` blocks unreviewed designs, stale source hashes, fake execution claims, and sloppy bug drafts before delivery.

```text
Read AGENTS.md and test the checkout coupon limit feature in repos/ using go2aitest.
```

> Or target a specific workflow:
>
> *"Read `AGENTS.md`. Use `qa-test-design` and `qa-code-review` to review `specs/refund.md` against `repos/order-api`, then run `go2aitest gate --stage design`."*

---

## Architecture & Real Proof

```mermaid
flowchart TD
    M[Manager Agent] -->|Assigns Scope + Independent Spec| W[Worker Agent]
    M -->|Raw Spec Only — Blind to Worker Output| R[Independent Reviewer Agent]
    W -->|Produces Manifest + Evidence| J[(workflow.json v2)]
    R -->|Derives Independent Checklist First| R2[Cross-Check & Rework]
    J --> R2
    R2 -->|Approved + SHA-256 Fingerprint| G{go2aitest gate}
    G -->|ready| D[Report + Markdown Cases + Optional OPML + Defect Drafts]
    G -->|pending / failed| M
```

<details>
<summary><strong>See live CLI output: Mutation Benchmark (6/6 mutants killed) &amp; Sample Quality Gates</strong></summary>

```text
$ make eval
python3 tools/go2aitest.py eval --candidate evals/inventory_sync/baseline-design.json
{
  "correct_expectations": 94,
  "total_cases": 94,
  "mutants_detected": 6,
  "mutants_total": 6,
  "missed": [],
  "passed": true
}

$ make demo
== 报告 Lint：sample-report.md ==
   缺陷表行数：1  按级别：{'P0': 0, 'P1': 1, 'P2': 0, 'P3': 0}
   已关联缺陷单：https://github.com/example/shop/issues/42
   ✓ 全部通过
== 缺陷草稿检查：sample-defect.md ==
   ✓ 结构与语言规范全部通过
  文档标题(head/title)：优惠券批量核销上限测试用例
  body 顶层节点：1 个 → 一、优惠券批量核销
  ✓ 无重复标题根节点
```

</details>

---

## Five Core Pillars

### 1. Stage-Gated Multi-Agent Workflow (`qa-workflow` + `workflow_check.py`)
Enforces Manager → Worker → Blind Reviewer handoffs across `design`, `review`, `whitebox`, and `deliver`. Every Schema v2 case maps to explicit `rules`, `risks` (`P0`–`P3`), 8 coverage dimensions (`normal`, `boundary`, `negative`, `lifecycle`, `timing`, `isolation`, `downstream`, `capacity`), structured assertions, and a concrete `failure_probe`.

### 2. Read-Only Source Atlas & SHA-256 Freshness (`source_atlas.py`)
Indexes symbols, imports, table hints, and route fragments across multi-language repos under `repos/` (Go, TS/JS, Vue, Python, Java, Kotlin, Rust, Proto, SQL) while excluding secrets and generated protobufs. Any modification in an anchored file — even uncommitted — invalidates prior approvals.

### 3. Browser Turbo (`skills/browser-turbo/`)
High-speed Puppeteer-Core CLI suite built for AI agents:
- `turbo-tree.js`: 1–2 KB visible interactive trees instead of full DOM dumps.
- `turbo-act.js --sniff`: batched form/click pipelines + live XHR capture.
- `turbo-mock.js`: browser-side response rewriting (`--pad`, `--empty`, `--drop`, `--set`, `--status`) for edge branches without polluting databases.
- `turbo-shot.js` / `turbo-shot-elegant.py`: `#e60012` bounding boxes + plain-language labels with viewport checks.
- `turbo-run.js`: PID-scoped tab cleanup and idle browser reaping.

### 4. Battle-Tested Guardrails & Linters (`test-guardrails` + `tools/qa-checks/`)
- **`test-guardrails`**: 20+ production-derived anti-pattern checks (dual-source truth, frontend-backend-permission alignment, business-key deduplication, CRUD reverse symmetry, incremental patch-after-create, webhook 3-stage checks, anti-flooding).
- **`report_lint.py` & `defect_lint.py`**: enforces dual-layer bug reports (plain-language Business Description vs Technical Analysis), evidence tags (`[需求 §x]` / `[实测复现]` / `[推断待确认]`), and exact defect-count consistency.
- **`md2opml.py` & `opml_to_outline.py`**: exports 5-level Markdown cases to universal OPML mind maps (XMind, MindNode, FreeMind, Feishu Mindnote).

### 5. Mutation-Based AI QA Benchmark (`evals/`)
Measures bug-catching power rather than prose length: candidate JSON cases earn zero mutation credit if their independent expected values are wrong, and must kill all 6 injected fault implementations (`zero_rejected`, `stale_overwrite`, `tenant_collision`, `partial_commit`, `snapshot_as_delta`, `equal_version_overwrite`).

---

## Quickstart

**Prerequisites**: Python 3.9+, Git (Node.js 18+ optional for `browser-turbo`).

```bash
git clone https://github.com/PolarisHenry/go2aitest.git
cd go2aitest

# Run full Python unit test suite, mutation benchmark, sample linters & JS syntax checks
make audit
```

Or run step by step:

```bash
make test     # 120 Python unit tests (zero external dependencies)
make eval     # Mutation-based QA benchmark (6/6 mutants)
make demo     # Runnable sample workflow, report-lint, defect-lint & OPML check
```

---

## Skills Catalog

<details open>
<summary><strong>13 Modular Engineering Skills included under <code>skills/</code></strong></summary>

| Skill | Responsibility |
|---|---|
| [`qa-init`](skills/qa-init/SKILL.md) | Guided 5-step onboarding (`"init"` / `"setup"` / `"初始化"`) |
| [`qa-workflow`](skills/qa-workflow/SKILL.md) | Manager / Worker / Blind-Reviewer orchestration & stage gates |
| [`qa-system-understanding`](skills/qa-system-understanding/SKILL.md) | Source-to-consumer flow tracing & SHA-256 anchor tracking |
| [`qa-test-design`](skills/qa-test-design/SKILL.md) | Short PRD review, 8-dimension modeling & `failure_probe` design |
| [`qa-code-review`](skills/qa-code-review/SKILL.md) | 28-dimension spec-driven code review & double-submit checks |
| [`qa-whitebox`](skills/qa-whitebox/SKILL.md) | Executable assertions, offline replay & recovery verification |
| [`qa-api-test`](skills/qa-api-test/SKILL.md) | Contract field audit, DB/MQ boundaries & webhook 3-stage checks |
| [`qa-ui-test`](skills/qa-ui-test/SKILL.md) | Source-anchored UI testing, persistence checks & `turbo-mock` |
| [`test-guardrails`](skills/test-guardrails/SKILL.md) | Cross-domain bug pattern checklist & evidence rules |
| [`browser-turbo`](skills/browser-turbo/SKILL.md) | Fast Puppeteer-Core CLI + `turbo-mock` + annotated screenshots |
| [`qa-case-export`](skills/qa-case-export/SKILL.md) | Strict 5-level Markdown & universal OPML mind-map generator |
| [`defect-filing`](skills/defect-filing/SKILL.md) | Dual-layer defect specification & plain-language linter |
| [`online-issue-triage`](skills/online-issue-triage/SKILL.md) | 5-step read-only production incident triage SOP |

</details>

---

## Documentation & Adapters

| Document | Description |
|---|---|
| [Architecture](docs/en/architecture.md) | Multi-agent blind review, SHA-256 fingerprinting & provenance matrix |
| [Quality & Acceptance Spec](docs/en/quality-spec.md) | Independent oracles, 8 coverage dimensions & delivery iron rules |
| [CLI & Tooling Guide](docs/en/cli-guide.md) | Full reference for `tools/go2aitest.py`, `atlas`, `opml` & `browser-turbo` |
| [Team Adapters Guide](docs/en/adapters.md) | Connect GitHub Issues (`gh`), Jira, Linear, Feishu & DB/Log CLIs |
| [Contributing](docs/CONTRIBUTING.md) | Guidelines for Skills, Guardrails, Mutation Evals & Adapters |

Released under the [MIT License](LICENSE).
