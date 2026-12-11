新需求与本轮重设计使用 `schema_version: 2`。本契约扩展 [v1 基础契约](manifest.md)；原有场景、阶段、命令和退出码不变，新增设计义务与结构化用例；执行证据按 [v1 基础契约的执行方式与阶段锚点](manifest.md#执行方式与阶段锚点) 登记 `method`。历史 v1 可继续检查，会提示未检查设计质量；不能通过改版本号伪造新设计完成。

## 顶层 `design`

| 数组 | 项目字段 | 校验 |
|---|---|---|
| `rules` | `id, statement, source_ids, status` | 非空；来源引用有效；`status` 为 `confirmed`/`unresolved`；`unresolved` 保留待确认缺口；每条规则有用例 |
| `risks` | `id, impact, priority` | 非空；写具体失败后果；`P0`/`P1`/`P2`/`P3`；每条风险有用例 |
| `dimensions` | `id, applicable, reason` | 八维各有且只有一条；明确适用/不适用理由；适用项有用例 |

八维 ID：`normal, boundary, negative, lifecycle, timing, isolation, downstream, capacity`。解释与设计方法见 [设计方法](../../qa-test-design/references/design-method.md)。规则/风险/场景/证据/用例 ID 全局唯一。不适用的维度不得由用例引用；缺环境不能作为不适用理由。

## 每条 `cases` 新增 `quality`

| 字段 | 要求 |
|---|---|
| `rule_ids, risk_ids, dimension_ids` | 各至少 1 个有效引用；只绑定该例真正验证的内容 |
| `priority` | `P0`/`P1`/`P2`/`P3`；不能低于引用风险的优先级 |
| `preconditions` | 非空；具体数据、账号/范围、状态与配置 |
| `steps` | 至少 1 条非空字符串；有序动作，入口/输入/等待条件可复现 |
| `assertions` | 至少 1 个对象，见下文 |
| `failure_probe` | 非空；举一种错误实现及哪条断言应失败，供人工评审语义 |
| `cleanup` | 非空；如何还原专属数据；只读也明确无需清理的依据 |

每个断言对象仅允许 `target, operator, expected, observation`：目标和观察方式非空；比较符仅 `eq/ne/lt/le/gt/ge/contains/absent/matches`；`expected` 必须显式存在（可为字符串、数字、数组、对象、`null`、`false`、`0`）。该结构是业务断言说明，工具不 `eval` 任何内容；断言真伪与充分性由评审和运行证据判断。

## 起步与迁移

业务适用性及用例质量按 [设计方法](../../qa-test-design/references/design-method.md#业务适用性检查从条件展开到具体断言) 展开。八维标签齐全不代表覆盖充分，`failure_probe` 非空不代表能检出错误；必须由独立 Reviewer 核对触发数据与断言的对应关系。

1. 从原始来源拆规则/失败后果，补八维适用性，不能直接从旧代码批量生成 `confirmed`。
2. 保留现有 ID 与阶段实际结果，为每例补 `quality`；只读基线与历史证据不在迁移时擅自修改。
3. 旧来源不能支撑的新期望记 `unresolved`；设计变化将 `coverage_review` 改回 `pending`，重评后才登记审批摘要。新用例执行阶段保持 `pending`/`blocked`，不能继承旧用例的 `passed`。
4. 运行 `design` 检查；有缺口保留，评审完成后运行严格检查，再进入审查与执行。

合成起步清单：[design-v2-example.json](design-v2-example.json)。检查命令：

```bash
python3 tools/go2aitest.py workflow --manifest skills/qa-workflow/references/design-v2-example.json --stage design --json
python3 -m unittest discover -s tests/qa_checks -p 'test_*quality*.py' -v
```

例子正常输出 `pending`，严格模式退出 1。复制后替换来源、版本、数据及范围，再补真实证据，不可刷新摘要绕过审查。

## 系统认知交接

业务工作流须登记 [system_context](system-context.md)，`gate` 阶段卡点要求记录本次源码与影响链，其内容进入设计摘要。真实业务使用 `repository` 模式，纯隔离教学/评测才可声明 `isolated`。
