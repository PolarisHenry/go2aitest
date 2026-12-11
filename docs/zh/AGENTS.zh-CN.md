# go2aitest 工作区入口（AGENTS.md — 中文模板）

> **唯一生效指导包原则**：本模板激活 **中文指导包（`docs/zh/` + `skills/`）**。若希望团队默认全中文运行，可将本文件覆盖至根目录 `AGENTS.md`。**AI 运行时只读激活的单一语言包，严禁同时加载 `docs/zh/` 与 `docs/en/` 造成上下文浪费**。

本仓库是 **go2aitest** —— 面向 AI Agent 与工程团队的证据驱动测试工程框架。被测源码统一挂载或克隆在 `repos/`（只读）。进入工作区后先读本文件按任务路由，再按需加载对应 Skill 与规范。

## 0. 文档职责与读取方式

| 文件 | 唯一职责 | 何时读 |
|---|---|---|
| 根目录 `AGENTS.md` | 任务路由、目录专职、权限与红线、激活语言包锁定 | 每次进入工作区 |
| [`docs/zh/quality-spec.md`](quality-spec.md) | 通用质量原则、证据分级、缺陷与交付判据 | 测试设计 / 执行 / 交付 |
| [`docs/zh/cli-guide.md`](cli-guide.md) | 统一 CLI、阶段门禁、浏览器引擎与评测命令手册 | 用到对应工具时按节查 |
| [`skills/README.md`](../../skills/README.md) | 阶段方法、护栏与专项 SOP 索引 | 按任务路由加载对应 Skill |

`CLAUDE.md` 仅指向根目录 `AGENTS.md`，不重复规则。权限以 `AGENTS.md` 为准，质量判据以 `docs/zh/quality-spec.md` 为准，阶段顺序以 `qa-workflow` 为准。用户明确指令与授权优先，未授权操作不因覆盖要求而扩大。

### AI-Native 初始化与环境接入

当用户在初始化或对话中直接给出仓库地址、访问令牌或需求链接/文件时，按以下规则自动判断并完成配置：
- **被测仓库与凭证**：先探测 `repos/` 现有软链/克隆及本机 SSH/`gh auth`/系统 Credential Helper。若用户提供了只读令牌，将其安全写入系统 Credential Helper 或 `.gitignore` 忽略的 `.env`（由 `auth_env` 引用），仅把纯净仓库信息写入 `config/repos.local.json`（参照 `config/repos.example.json`），再执行 `./scripts/sync-repos.sh` 同步至 `repos/`；避免将明文令牌写入 JSON 配置、`.git/config` 或终端日志。详规见 [`docs/zh/adapters.md`](adapters.md) §4。
- **需求文档来源**：兼容本地文件/对话、代码仓 `docs/` 与 `gh issue view`、在线文档 MCP/CLI（需检查内嵌图、删除线与未解决评论），以及通过 [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) 反问补全的一句话需求。详规见 [`docs/zh/adapters.md`](adapters.md) §3。

## 1. 按任务类型路由

| 任务类型 | 入口 Skill / 文档 |
|---|---|
| 工作区初始化与环境就绪引导（`初始化` / `init` / `setup`） | [`qa-init`](../../skills/qa-init/SKILL.md) + [`adapters.md`](adapters.md) |
| 新需求开测、完整回归、流程编排 | [`qa-workflow`](../../skills/qa-workflow/SKILL.md) + [`quality-spec.md`](quality-spec.md) |
| 需求分析、短 PRD 评审、提产品疑义 | [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) · [`qa-test-design`](../../skills/qa-test-design/SKILL.md) |
| 系统认知、调用链与影响面分析 | [`qa-system-understanding`](../../skills/qa-system-understanding/SKILL.md) + `tools/go2aitest.py atlas` |
| 测试侧代码审查（早期 CR / 影响穿透） | [`qa-code-review`](../../skills/qa-code-review/SKILL.md) |
| 白盒测试与离线重放 | [`qa-whitebox`](../../skills/qa-whitebox/SKILL.md) |
| 接口与集成边界测试 | [`qa-api-test`](../../skills/qa-api-test/SKILL.md) |
| 页面端到端实测与接口拦截模拟 | [`qa-ui-test`](../../skills/qa-ui-test/SKILL.md) + [`browser-turbo`](../../skills/browser-turbo/SKILL.md) |
| 线上问题五步排查 | [`online-issue-triage`](../../skills/online-issue-triage/SKILL.md) |
| 通用测试护栏与高危反模式检查 | [`test-guardrails`](../../skills/test-guardrails/SKILL.md) |
| 用例结构化输出与 OPML 思维导图导出 | [`qa-case-export`](../../skills/qa-case-export/SKILL.md) |
| 缺陷编写、双层结构审计与提单 | [`defect-filing`](../../skills/defect-filing/SKILL.md) + `tools/go2aitest.py defect-lint` |
| 变异测试设计能力评测 | [`evals/README.md`](../../evals/README.md) + `tools/go2aitest.py eval` |
| 接入团队私有工具（DB/日志/工单） | [`docs/zh/adapters.md`](adapters.md) |

高危模式按本轮业务风险选读 `test-guardrails` 相关条目；日常单次查数或框架维护不强制启动完整业务验收流程。

## 2. 工作流与多 Agent 协作

主 Agent 担任 **Manager**，调用运行时多 Agent 工具分派 **Worker** 与 **独立盲审 Reviewer**（详见 [`qa-workflow`](../../skills/qa-workflow/SKILL.md#主控worker与reviewer)）：
1. **盲审原则**：Reviewer 在独立上下文中先读原始需求与基线独立列出检查要点，再核对 Worker 产物；同一 Agent 不得自审自批。
2. **返工闭环**：发现缺口由原 Reviewer 复核关闭，不绕过或自动超时放行。
3. **本地清单**：Manager 维护 `tests/workflows/<需求名>/workflow.json`（Git 忽略，不提交），新设计使用 `schema_version: 2` 及 `system_context`。
4. **交付文件名约定**：`deliverables/requirements/<需求名>-需求分析.md`、`deliverables/tech_analysis/<需求名>-技术方案分析.md`、`deliverables/test_case/<需求名>-测试用例.md`（按需可另导出 `.opml` 思维导图）、`deliverables/reports/<需求名>-测试报告.md`。（AI 逐条执行与门禁校验仍以 `tests/workflows/<需求名>/workflow.json` 为唯一真相源。）

## 3. 目录专职（东西放哪）

| 目录 | 允许内容与约束 |
|---|---|
| `docs/` | 分语言规范、CLI 手册、架构解析与适配器文档（`docs/zh/` 与 `docs/en/`） |
| `tools/`、`scripts/` | 通用 CLI、门禁引擎、初始化与质量检查脚本；不放一次性调试与个人凭据 |
| `skills/` | 可复用方法论 SOP 与自动化技能；新增 Skill 须在 `skills/README.md` 登记 |
| `evals/` | 独立契约与变异体评测基准（含参考实现与缺陷注入模型） |
| `examples/` | 脱敏可运行工作流示例与自定义 Skill 模板 |
| `repos/` | 被测源码只读挂载区（Git 忽略）；严禁写入测试残留或污染工作树 |
| `deliverables/` | 正式交付物（`requirements/`、`tech_analysis/`、`test_case/*.md` 及可选 `.opml`、`reports/*.md`） |
| `tests/` | 框架回归单测、合成夹具；`tests/workflows/` 存放每轮本地清单（Git 忽略） |

临时探查脚本、抓包与中间转换文件写入系统 `/tmp/` 或自动创建的 `.tmp/`（Git 忽略），**任务结束后立即删除**。

## 4. 十条核心操作红线

1. **独立期望先行**：从原始需求、官方契约与已确认规则独立推导期望，禁止从被测源码或旧单测反抄“正确答案”。
2. **禁止自指验证**：不得用被测代码的常量、注释或自写副本单测证明需求正确，结论必须锚定外部真值。
3. **被测源码只读**：`repos/` 只读，不擅自 `checkout`/`reset`/修改源码；白盒需要隔离构建时使用临时副本并在结束后校验工作树干净。
4. **证据分层诚实**：代码走读、Mock 模拟（如 `turbo-mock`）、白盒执行、接口实测、页面实测与真实外部回执分别登记，严禁互相冒充。
5. **页面实测先看源码**：先读前端路由与组件源码定锚选择器，保持原生视口（`defaultViewport: null`）不缩放，操作完成后校验持久化并回收浏览器实例。
6. **版本与环境对齐**：开测前校验受测仓库分支/HEAD 与目标环境部署一致，报告头如实记录版本基线。
7. **环境与数据隔离**：需求测试与回归严禁读写生产库；造数遵循「自种自清」，改存量数据前快照并在测后还原复查。
8. **外部调用保护**：默认不直接或间接触发真实第三方外呼或生产变更；优先历史真实报文与浏览器侧拦截；确需真机验证须事先确认端点、次数与还原方案。
9. **防暴力测试护栏**：接口并发与列表导出遵循窄边界与小并发，避免打垮共享测试环境；遇到慢查询/卡顿立即熔断并留证提单。
10. **Git 授权原则**：未收到明确提交或推送指令时，不自动执行 `git commit` 或 `git push`；个人 Token、密钥与敏感报文严禁入库。

## 5. 经验沉淀与写作规范

- **经验沉淀**：新踩坑经核实根因与适用范围后，优先固化为检查脚本、Lint 规则或 `test-guardrails` 检索条目，不机械堆砌全局空泛口号。
- **写作与引用**：先结论后证据，面向读者讲具体实体、数字、规则与影响；推断显式标「待确认」，不虚构受害实体；字段/金额对比用表格，正文不堆砌套话与浮夸图标。
