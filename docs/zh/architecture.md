# go2aitest 工程架构设计

go2aitest 将 AI 辅助测试视为一条**可验证、可机检的工程流水线**，而非一次性的提示词问答。下文阐述防止 AI 产生“虚假通过”、看源码反抄错误答案或跳过高风险验证层的核心架构支柱。

---

## 1. 多 Agent 分权协作：Manager / Worker / 独立盲审 Reviewer

```mermaid
flowchart TD
    M[Manager 主控 Agent] -->|派发范围 + 独立规格 + 版本基线| W[Worker 执行 Agent]
    M -->|只发原始规格 — 对 Worker 产物盲审| R[独立 Reviewer Agent]
    W -->|产出设计 / 代码审查 / 执行证据| J[(workflow.json v2)]
    R -->|先独立推导检查要点| R2[交叉核验与打回返工]
    J --> R2
    R2 -->|缺断言或漏边界| W
    R2 -->|审核通过并写入 SHA-256 指纹| G{阶段门禁: go2aitest gate}
    G -->|ready| D[交付物: 报告 + OPML 用例 + 双层缺陷草稿]
    G -->|pending / failed| M
```

### 为什么必须强制「盲审」？
当同一个大模型会话既编写测试又审查测试时，确认偏误几乎必然发生。go2aitest 在结构与流程上强制隔离：
1. `workflow_check.py` 在程序层直接拒绝 `coverage_review.reviewer` 与 `designer` 相同的清单（忽略大小写）；
2. `qa-workflow` 强制要求 Reviewer 采用两步式盲审协议：在看到 Worker 产物**之前**，先依据原始需求与契约独立列出业务规则与失败路径，再核对 Worker 用例的覆盖度与 `failure_probe` 区分力。

---

## 2. SHA-256 设计指纹与源码文件级新鲜度校验

```mermaid
flowchart LR
    Design[规则 + 风险 + 八维覆盖 + 用例质量 + 系统上下文] -->|规范化 JSON| Hash[SHA-256 设计指纹]
    Hash -->|回填至| CR[coverage_review.design_sha256]
    Code[repos/ 下的被测源码] -->|SHA-256 + 行号边界| Anchor[system_context.anchors]
    Code -->|git rev-parse HEAD| Rev[revisions 基线]
    CR --> Check{workflow_check.py}
    Anchor --> Check
    Rev --> Check
    Check -->|指纹或源码哈希不匹配| Pending[自动降级为 pending — 必须重审]
```

- **补全执行状态不破坏设计审批**：在白盒、API 或 UI 阶段补充运行状态和 `evidence[]` 不会改变 `design_fingerprint()`。
- **任何设计或源码漂移立即失效**：只要修改规则、风险、断言、`system_context`，或修改 `repos/` 下已锚定的源码文件（哪怕尚未产生新的 git commit），`workflow_check.py` / `system_context.py` 会立即将其标记为 `pending`。

---

## 3. 证据分级与防冒充矩阵（`kind` × `method` × `stage`）

`workflow_check.py` 在门禁层阻止低层级证据冒充高层级验证：

| 验证阶段 | 允许的 `kind` | 必需的 `method` 执行锚点 | 被拦截的冒充行为 |
|---|---|---|---|
| `review` | `review` | 不适用 | 静态走读不能声明执行通过 |
| `whitebox` | `execution` | `unit` / `mock` / `sql` 等 | 仅代码审查（`review`）无法通过白盒阶段 |
| `api`（常规场景） | `execution` 或 `real` | 至少包含一个 `api`、`integration` 或 `third_party` | 仅凭 `sql` 查数或 `unit` 无法通过接口阶段 |
| `api`（`external` 外部场景） | 仅允许 `real` | `api` 或 `third_party` | `mock` 或普通 `execution` 无法通过外部真实回执要求 |
| `ui` | `execution` 或 `real` | 至少包含一个 `ui` | 仅凭 `api` 或 `sql` 无法通过页面阶段 |

此外，只要 `revisions` 或 `system_context.anchors` 包含前端仓库/文件锚点（如 `frontend`、`*_fe`、`.vue`、`.tsx`、`.jsx`），`deliver` 阶段强制要求至少存在一条真实 UI 验证用例。

---

## 4. 基于变异注入的 AI QA 能力评测（`evals/`）

传统评估往往数行数或检查格式，go2aitest 直接度量**发现真实 Bug 的能力**：
1. 候选用例集（纯 JSON 数据，不执行任何候选代码）先与独立参考实现 `engine.evaluate(batches)` 逐字段比对；
2. 期望填写错误的用例，哪怕意外触发了变异体，**检错分一律记为 0**；
3. 仅期望 100% 正确的用例会被喂入 6 个典型故障实现（如 `zero_rejected`、`stale_overwrite`、`tenant_collision`、`partial_commit`、`snapshot_as_delta`、`equal_version_overwrite`），计算真实变异体杀死率。

---

## 5. Browser Turbo 高速浏览器管线

```text
Agent ──▶ turbo-tree.js (1–2 KB 可见交互树，替代全量 DOM)
      ──▶ turbo-act.js --actions '[...]' --sniff (批量表单点击 + XHR 抓包)
      ──▶ turbo-mock.js (浏览器侧响应改写，逼出难以构造的极限分支)
      ──▶ turbo-shot-elegant.py (纯红框 + 业务人话旁注 + 视口边界自检)
      ──▶ turbo-run.js / lifecycle.js (按进程生命周期绑定 Tab 与空闲自动回收)
```

---

## 6. 团队适配器扩展模型

go2aitest 核心门禁、源码索引、质量 Linter 与浏览器引擎保持 100% 厂商中立。团队自有的数据库只读查询、服务日志检索、PRD 文档源以及缺陷跟踪系统（GitHub Issues / Jira / Linear / 飞书项目），均可按 [`adapters.md`](adapters.md) 的模式接入。
