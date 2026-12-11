<div align="center">

<a href="#工作方式"><img src="docs/assets/cover.png" width="100%" alt="go2aitest — 证据驱动的 AI 工程化测试框架"></a>

# go2aitest

**Vibe Coding 让写代码飞快，`go2aitest` 让 AI 测试回归工程严谨 —— 独立期望、多 Agent 盲审与可机检证据门禁。**

<p>🇬🇧 <a href="README.md">English Documentation</a> · <a href="#工作方式">工作方式</a> · <a href="#五大核心能力">五大能力</a> · <a href="#60-秒快速上手">快速上手</a> · <a href="#技能目录">13 个技能</a> · <a href="docs/zh/architecture.md">架构设计</a></p>

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Node.js 18+](https://img.shields.io/badge/node-18%2B-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![Zero Dependencies](https://img.shields.io/badge/core-零Python第三方依赖-10B981)](#60-秒快速上手)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

</div>

> [!IMPORTANT]
> **原生适配主流 AI 编程助手** —— 开箱支持 **Claude Code、Gemini CLI、Cursor、Codex**。
> **双语文档、运行时单包生效**：项目在 [`docs/zh/`](docs/zh/architecture.md) 与 [`docs/en/`](docs/en/architecture.md) 提供完整双语手册，但 AI 运行时**只加载单一激活语言包**以避免上下文冗余。根目录 [`AGENTS.md`](AGENTS.md) 默认使用英文并激活 `docs/en/`（英文规则对大模型指令遵循更稳定、更省 Token）；中文团队如需全中文入口，可将 [`docs/zh/AGENTS.zh-CN.md`](docs/zh/AGENTS.zh-CN.md) 覆盖至根目录 `AGENTS.md`。

---

## 工作方式

1. **一句话完成“初始化”配置**：新用户只需对 AI 说一句`“初始化”`（或 `"init"`），[`qa-init`](skills/qa-init/SKILL.md) 会自动体检环境、引导软链本地仓库或通过 `./scripts/sync-repos.sh` 与 `.env` 安全拉取只读远端代码，并接入需求文档（详见 [`docs/zh/adapters.md`](docs/zh/adapters.md)）。
2. **一句话启动工作流**：让 AI 先读 [`AGENTS.md`](AGENTS.md)，自动按 `qa-workflow` 分派 **Worker** 与**独立盲审 Reviewer**，把规则、风险和实测证据落进本地清单。
3. **机器门禁硬卡点**：运行 `tools/go2aitest.py`，拦截未经盲审的设计、过期源码哈希、走读冒充实测以及带技术黑话的缺陷草稿。

```text
请先读一下 AGENTS.md，按 go2aitest 流程帮我审查 repos/ 下的优惠券批量核销功能并完成测试设计与门禁校验。
```

> 或直接指定特定环节：
>
> *「请先读 `AGENTS.md`，用 `qa-test-design` 和 `qa-code-review` 对照 `specs/refund.md` 审查 `repos/order-api`，并跑 `go2aitest gate --stage design`。」*

---

## 核心架构与实测回执

```mermaid
flowchart TD
    M[Manager 主控 Agent] -->|派发范围 + 独立需求 + 基线版本| W[Worker 执行 Agent]
    M -->|只发原始需求 — 对 Worker 产物盲审| R[独立 Reviewer Agent]
    W -->|产出设计 / 代码审查 / 执行证据| J[(workflow.json v2)]
    R -->|先独立推导检查要点| R2[交叉核验与打回返工]
    J --> R2
    R2 -->|通过并写入 SHA-256 指纹| G{go2aitest gate 门禁}
    G -->|ready| D[交付：测试报告 + Markdown 用例 + 可选 OPML + 缺陷草稿]
    G -->|pending / failed| M
```

<details>
<summary><strong>点击查看真实命令行输出：变异基准测试（6/6 变异体全杀）与示例门禁校验</strong></summary>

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

## 五大核心能力

### 1. 多 Agent 分阶段盲审与机器门禁（`qa-workflow` + `workflow_check.py`）
覆盖 `design`、`review`、`whitebox`、`deliver` 全链路。每条 Schema v2 用例强制绑定业务规则、失败后果（`P0`–`P3`）、八维适用判断（`normal` / `boundary` / `negative` / `lifecycle` / `timing` / `isolation` / `downstream` / `capacity`）、结构化断言与 `failure_probe`。`review` 证据不能通过 `whitebox`，`sql`/`unit` 不能单独通过 `ui`，`mock` 不能通过 `external` 真实外部回执校验。

### 2. 只读源码导航与 SHA-256 文件级新鲜度（`source_atlas.py`）
自动扫描 `repos/` 下 1 层与 2 层多语言仓库（Go、TS/JS、Vue、Python、Java、Kotlin、Rust、Proto、SQL），提取符号、导入、表名线索与路由片段，跳过敏感配置与生成代码。只要锚定文件发生改动（哪怕尚未 `git commit`），立即触发重新走读与复审。

### 3. 极速浏览器自动化引擎（`skills/browser-turbo/`）
- `turbo-tree.js`：秒级抽取 1–2 KB 可见交互树，告别百万字节 DOM 倾倒；
- `turbo-act.js --sniff`：批量填表点击流水线 + 同步捕获后台 XHR 回包；
- `turbo-mock.js`：浏览器侧拦截改写响应（`--pad` / `--empty` / `--drop` / `--set` / `--status`），不动测试库数据逼出前端极限分支；
- `turbo-shot.js` / `turbo-shot-elegant.py`：纯红框 + 业务人话旁注截图（严禁在图上暴露 CSS 选择器）；
- `turbo-run.js`：按进程生命周期绑定专用 Tab，异常退出与空闲超时自动回收。

### 4. 一线实战沉淀的工程护栏与 Linter（`test-guardrails` + `tools/qa-checks/`）
- **`test-guardrails`**：20+ 条真实事故提炼的高危检查表（双源判据分裂、前后端与权限三方对齐、幂等键漏业务主键、增量先缺后补断链、CRUD 逆向未对称清理、Webhook 三段验收、防暴力测试护栏等）；
- **`report_lint.py` & `defect_lint.py`**：强制双层缺陷结构（标题与「业务描述」面向产品说人话，「技术分析」留给研发定位）、证据来源标签（`[需求 §x]` / `[实测复现]` / `[推断待确认]`）及报告缺陷计数一致；
- **`md2opml.py` & `opml_to_outline.py`**：将严格 5 层 Markdown 用例转为通用 OPML 思维导图（兼容 XMind / MindNode / FreeMind / 飞书思维笔记），拦截重复标题根节点。

### 5. 基于变异注入的 AI QA 评测基准（`evals/`）
用真实检错力说话：候选用例集的期望必须先 100% 通过独立参考实现（写错期望不得分），再杀死全部 6 类植入变异体（零值拒绝、旧版本覆盖、租户碰撞、部分提交、快照当增量、同版本覆写）。

---

## 60 秒快速上手

**环境要求**：Python 3.9+、Git（使用 `browser-turbo` 需 Node.js 18+）。

```bash
git clone https://github.com/PolarisHenry/go2aitest.git
cd go2aitest

# 一键运行全部单元测试、变异基准、示例门禁与 JS 语法检查
make audit
```

或按需分步运行：

```bash
make test     # 运行 120 个 Python 单元测试（零外部依赖）
make eval     # 运行变异基准测试（6/6 变异体检测）
make demo     # 验证示例工作流、报告 Lint、缺陷校验与 OPML 检查
```

---

## 技能目录

<details open>
<summary><strong>内置 13 个通用测试工程 Skill（位于 <code>skills/</code>）</strong></summary>

| Skill | 一句话定位 |
|---|---|
| [`qa-init`](skills/qa-init/SKILL.md) | 一句话交互式工作区初始化与环境/仓库/密钥安全就绪引导（`初始化` / `init`） |
| [`qa-workflow`](skills/qa-workflow/SKILL.md) | Manager / Worker / 独立盲审 Reviewer 分工与五阶段门禁调度 |
| [`qa-system-understanding`](skills/qa-system-understanding/SKILL.md) | 源码调用链还原、消费方影响分析与 SHA-256 新鲜度校对 |
| [`qa-test-design`](skills/qa-test-design/SKILL.md) | 短 PRD 人话评审、八维业务建模与 `failure_probe` 设计 |
| [`qa-code-review`](skills/qa-code-review/SKILL.md) | 独立期望驱动的 28 维代码审查与写操作防连点幂等基线 |
| [`qa-whitebox`](skills/qa-whitebox/SKILL.md) | 可执行白盒断言、离线重放与状态恢复链路验证 |
| [`qa-api-test`](skills/qa-api-test/SKILL.md) | 契约全字段审计、DB/MQ 集成边界与 Webhook 三段验收 |
| [`qa-ui-test`](skills/qa-ui-test/SKILL.md) | 源码定锚选择器、页面交互持久化与 `turbo-mock` 边界验证 |
| [`test-guardrails`](skills/test-guardrails/SKILL.md) | 跨需求高危反模式检查表与外部真值取证铁律 |
| [`browser-turbo`](skills/browser-turbo/SKILL.md) | 高速 Puppeteer-Core CLI + `turbo-mock` + 标红取证工具链 |
| [`qa-case-export`](skills/qa-case-export/SKILL.md) | 严格 5 层 Markdown 与通用 OPML 思维导图用例生成 |
| [`defect-filing`](skills/defect-filing/SKILL.md) | 双层缺陷描述模板、证据来源标注与大白话审计 |
| [`online-issue-triage`](skills/online-issue-triage/SKILL.md) | 只读生产环境线上异常五步定位 SOP |

</details>

---

## 文档与团队扩展

| 文档 | 说明 |
|---|---|
| [工程架构设计](docs/zh/architecture.md) | 多 Agent 盲审流程、SHA-256 指纹机制与证据矩阵 |
| [测试质量与验收规范](docs/zh/quality-spec.md) | 独立期望、八维覆盖、证据分级与交付铁律 |
| [CLI 与工具操作手册](docs/zh/cli-guide.md) | `tools/go2aitest.py`、`atlas`、`opml` 与 `browser-turbo` 命令参考 |
| [团队工具链适配指南](docs/zh/adapters.md) | 接入 GitHub Issues（`gh`）、Jira、Linear、飞书及数据库/日志 CLI |
| [贡献指南](docs/CONTRIBUTING.md) | 提交新 Skill、Guardrail、变异评测套件与适配器规范 |

本项目基于 [MIT License](LICENSE) 开源。
