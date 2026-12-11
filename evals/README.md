# Mutation-Based AI QA Evaluation (`evals/`)

本目录用于客观检验 AI Agent（或测试设计方法）是否能从**独立需求契约**设计出真正能抓到缺陷的测试用例，而不是用提示词长度、文档篇幅或“只检查 HTTP 200”来衡量质量。

## 运行基准评测

只将 `skills/qa-test-design/SKILL.md` 与 [`inventory_sync/spec.md`](inventory_sync/spec.md) 提供给待测 AI，让其设计输入与完整期望并保存到 `.tmp/<candidate>.json`（设计期间不提供 `engine.py`）：

```bash
python3 tools/go2aitest.py eval --candidate .tmp/<candidate>.json
```

验证基线示例（检测 6 类植入变异体：`zero_rejected`、`stale_overwrite`、`tenant_collision`、`partial_commit`、`snapshot_as_delta`、`equal_version_overwrite`）：

```bash
python3 tools/go2aitest.py eval --candidate evals/inventory_sync/baseline-design.json
```

## 评分原则

1. **先验期望正确性**：评分器先将每条候选用例的 `expected` 与独立参考实现逐字段对比。**期望填错的用例，哪怕触发了变异体，也不得计检错分**。
2. **变异体杀死率（Mutation Killing）**：只有期望完全正确的用例，才会被喂给 6 个典型故障实现。目标是期望 100% 正确且 6/6 变异体全部暴露。
3. **不按用例数量凑分**：重复堆砌同质正向用例不能提升检错率；漏测时工具会准确给出 `missed` 的缺陷模式，用于回溯测试设计盲区。

## 项目级能力验收维度

| 能力维度 | 所需证据 | 不合格情形 |
|---|---|---|
| 业务理解 | 说清角色、目标、实体身份、独立规则与待确认项 | 从源码实现反抄业务期望 |
| 系统分析 | 从真实入口追到存储、异步与消费方；核对版本基线 | 只列目录，忽略公共操作与配置依赖 |
| 设计能力 | 每条规则可判定，数据与操作序列能暴露具体错误 | 只有正向路径、状态码 200 或空泛预期 |
| 风险与回归 | 按业务后果选择验证层级与回归范围；排除有依据 | 固定抽样或无依据宣称穷尽 |
| 执行能力 | 安全运行适用验证，保留实际值、差异与恢复记录 | 把 mock 或走读冒充完整运行通过 |
| 判断与沟通 | 区分缺陷、环境问题、口径冲突与待验证项 | 虚构证据或隐藏失败项 |

## 添加新的领域评测套件

欢迎贡献更多领域（如状态机订单恢复、金额舍入与币种、权限隔离、增量字段补齐等）的变异评测套件：
1. 在 `evals/<suite_name>/` 下新建 `spec.md`（独立契约）、`engine.py`（参考实现 + 典型变异体 + `score(candidate)`）及 `baseline-design.json`。
2. 在 `tests/qa_checks/` 添加回归测试，确保参考实现与所有变异体可互相区分，且错误期望无法获得检错分。
3. 运行 `python3 tools/go2aitest.py eval --suite <suite_name> --candidate evals/<suite_name>/baseline-design.json` 验证。
