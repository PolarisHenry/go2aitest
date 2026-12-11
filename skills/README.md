# Skill 索引 · 按任务类型选用

> go2aitest 采用模块化 Skill 架构：主 Agent（或人工）先读 [`AGENTS.md`](../AGENTS.md) 确定权限与红线，再按任务路由到对应 Skill。
> 统一结构约定：每个 `SKILL.md` 均遵循 **定位一句话 → 前置契约 → 标准流程 → 踩过的坑（Pitfalls）→ 交付自检 → 参考实现**。

## 核心测试流程技能（Phase Skills）

| Skill | 一句话定位 | 触发场景 | 参考实现 |
|---|---|---|---|
| `qa-workflow` | Manager 分派 Worker 与独立盲审 Reviewer，逐阶段门禁、返工复审、统一提单与报告 | 新需求开测、回归验证、测试流程编排 | [`qa-workflow/SKILL.md`](qa-workflow/SKILL.md)、[`manifest-v2.md`](qa-workflow/references/manifest-v2.md) |
| `qa-system-understanding` | 源码业务链路还原、消费方反向影响分析与文件 SHA-256 新鲜度校验 | 系统认知、架构理解、需求设计前、跨模块回归 | [`qa-system-understanding/SKILL.md`](qa-system-understanding/SKILL.md)、[`system-context.md`](qa-workflow/references/system-context.md) |
| `qa-test-design` | 需求分析与短 PRD 评审 + 独立规则 → 失败后果 → 八维适用性 → 结构化断言 → 反例评审 | 需求评审、场景发散、测试设计、覆盖评审 | [`prd-review.md`](qa-test-design/references/prd-review.md)、[`design-method.md`](qa-test-design/references/design-method.md) |
| `qa-code-review` | 独立期望驱动的 28 维测试侧代码审查，追踪公共入口、传参、存储与防重幂等 | 测试侧代码审查、影响分析、修复审查 | [`review-practices.md`](qa-code-review/references/review-practices.md) |
| `qa-whitebox` | 执行真实代码断言与离线重放，核验状态字段、异常与逆向恢复（走读不冒充执行） | 白盒测试、离线重放、已有测试复验 | [`qa-whitebox/SKILL.md`](qa-whitebox/SKILL.md) |
| `qa-api-test` | 按鉴权、序列化、配置、DB/MQ 与外部交互风险验证真实接口链路与全字段审计 | 接口测试、Webhook 三段验收、异步消费补证 | [`qa-api-test/SKILL.md`](qa-api-test/SKILL.md) |
| `qa-ui-test` | 源码锚定选择器，按交互、权限、回显、持久化风险执行浏览器实测 | 页面测试、表单/列表/导入/导出验收 | [`qa-ui-test/SKILL.md`](qa-ui-test/SKILL.md) |

## 工程护栏与专项能力技能（Guardrails & Tooling Skills）

| Skill | 一句话定位 | 触发场景 | 参考实现 |
|---|---|---|---|
| `qa-init` | 一句话交互式工作区初始化与环境/仓库/密钥安全就绪引导 | “初始化 / init / setup / 配置环境 / 首次上手” | [`qa-init/SKILL.md`](qa-init/SKILL.md) |
| `test-guardrails` | 跨需求复用的测试铁律与高危反模式检查表（双源判据、幂等、全字段、增量补齐等） | 开始任何测试任务、写测试报告、回归评审 | [`test-guardrails/SKILL.md`](test-guardrails/SKILL.md)、[`incremental-data.md`](test-guardrails/references/incremental-data.md) |
| `browser-turbo` | 高速浏览器实测引擎（秒级语义交互树、批量流水线、接口改写 `turbo-mock`、标红截图） | 页面实测、表格数据提取、接口响应模拟、缺陷截图标红 | [`browser-turbo/SKILL.md`](browser-turbo/SKILL.md) |
| `qa-case-export` | 已评审设计 → 结构化 5 层 Markdown 与通用 OPML 思维导图用例 | “生成测试用例 / 写用例 / PRD 转用例 / 思维导图用例” | [`md2opml.py`](qa-case-export/md2opml.py) |
| `defect-filing` | 双层缺陷描述规范（大白话业务描述 + 技术分析）、来源标注与 `defect_lint.py` 守卫 | “提单 / 提 Bug / 缺陷草稿审计 / 缺陷规范检查” | [`defect-template.md`](defect-filing/references/defect-template.md) |
| `online-issue-triage` | 生产环境线上异常五步排查 SOP（路由定性 → 数据取证 → 日志追踪 → 代码锚定 → 三件套结论） | “排查线上问题 / 线上异常 / 报错定位 / 告警排查” | [`online-issue-triage/SKILL.md`](online-issue-triage/SKILL.md) |

## 推荐调用顺序

- **首次使用**：直接发 `初始化` / `init`，按 `qa-init` 五步完成体检、语言包选择与 `repos/` 安全挂载。
- **新需求开测**：`qa-workflow` 总调度 → `qa-test-design`（阶段 1 含 PRD 评审）→ `qa-system-understanding` & `qa-code-review`（阶段 2）→ `qa-whitebox` / `qa-api-test` / `qa-ui-test`（阶段 4，UI 复用 `browser-turbo`）→ 提单走 `defect-filing` → 交付跑 `tools/go2aitest.py gate --stage deliver`。`test-guardrails` 贯穿各阶段。
- **线上故障排查**：`online-issue-triage` 一个 Skill 闭环（只读取证，不直接修改生产数据）。
