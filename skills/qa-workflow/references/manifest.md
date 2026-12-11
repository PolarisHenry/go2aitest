新设计使用 [v2 设计契约](manifest-v2.md)。`gate` 阶段卡点默认要求 v2；历史 v1 可直接使用 `workflow` 复核。本页保留 v1 基础结构与阶段规则，v2 继承这些规则并增加设计质量义务。

阶段清单使用 JSON，记录「来源 → 场景 → 用例 → 审查/执行 → 证据」。校验器只读本地文件，不查库、不访问外网链接、不执行测试、也不自动提交。

清单为每轮业务测试的本地检查输入，默认放 Git 忽略的 `tests/workflows/<需求名>/workflow.json`，不随需求提交。证据优先引用已有交付物的具体章节，不要求复制正文或为每项断言单独建文件。

## 运行与结论

```bash
python3 tools/go2aitest.py workflow --manifest .tmp/qa-workflow.json --stage design --json
python3 tools/go2aitest.py workflow --manifest .tmp/qa-workflow.json --stage review --require-complete
python3 tools/go2aitest.py workflow --manifest .tmp/qa-workflow.json --stage whitebox --require-complete
python3 tools/go2aitest.py workflow --manifest .tmp/qa-workflow.json --stage deliver --require-complete
```

| 阶段 | 必须完成的登记 |
|---|---|
| `design` | 独立场景覆盖审查；每条适用场景至少一个用例 |
| `review` | `design` 全部要求 + 每条用例的 Code Review |
| `whitebox` | `review` 全部要求 + 白盒执行或有依据的不适用判断 |
| `deliver`（默认） | `whitebox` 全部要求 + API、UI 适用性及必要执行 |

所有阶段都会校验完整文件的类型、引用、证据和修订，不接受后续阶段填写的无效数据。尚未执行的阶段可保持 `pending`。

| 结论 | 含义 | 默认退出码 | 加 `--require-complete` |
|---|---|---|---|
| `ready` | 所选阶段的登记条件满足 | 0 | 0 |
| `pending` | 有待审查、待执行、受阻或需要重新审查的缺口 | 0 | 1 |
| `failed` | 结构/引用/证据错误，或所选阶段已有失败项 | 1 | 1 |

`--json` 输出 `conclusion`、`stage`、`errors`、`gaps`、`failures`、`summary`。文件不存在、无效 JSON、顶层非对象等输入返回错误与非零退出码。

**`ready` 只表示已登记条件满足，不代表工具发现了所有场景，也不代表工具证明了证据真实、断言正确或功能通过。**

## 顶层契约（`schema_version: 1`）

未列出的字段一律报错。所有 `id` 在整个清单内唯一；所有引用必须存在，引用数组不得重复。

| 字段 | 类型与要求 |
|---|---|
| `schema_version` | 整数 `1` |
| `requirement` | 非空需求名称或编号 |
| `designer` | 非空设计人/Agent 身份；审查人不得相同（忽略大小写及首尾空格） |
| `revisions` | 非空对象，仓库标识 → 7–64 位十六进制 commit hash；不用分支名 |
| `sources` | 非空数组，每项 `{id, reference}`；记录独立期望来源 |
| `coverage_review` | 覆盖审查对象，见下文 |
| `scenarios` | 非空场景数组，见下文 |
| `cases` | 用例数组；每条适用场景必须至少被一条用例引用 |
| `evidence` | 证据数组，可先为 `[]`；每项见下文 |

`reference` 为非空本地文件路径或 HTTP(S) URL。本地路径相对于清单目录解析，可附 `#章节`；必须是存在且非空的文件。URL 禁止内嵌账号密码，只检查格式，不访问内容。

`revisions` 是人工确认的被测版本基线，必须与实际执行/部署环境对应。

## 场景、用例与方法适用性

场景字段：

| 字段 | 类型与要求 |
|---|---|
| `id`、`title` | 非空字符串 |
| `source_ids` | 至少一个来源 ID；官方契约、需求和业务规则先形成期望，再核对代码 |
| `applicable` | 显式布尔值 |
| `exclusion_reason` | 不适用时必填非空理由；适用场景不得填非空理由 |
| `tags` | 可选数组，仅允许 `external`、`integration`、`ui` |

用例字段：`id`、`title`、`scenario_ids`（至少一个适用场景 ID）、`expectation`（非空可判定业务期望）、`source_ids`（至少一个来源 ID），以及 `review`、`whitebox`、`api`、`ui` 四个阶段对象。

每个阶段对象允许以下字段：

| 字段 | 类型与要求 |
|---|---|
| `status` | `pending`（默认）、`passed`、`failed`、`blocked`、`skipped` |
| `required` | 布尔值；`review`/`whitebox` 默认 true，API/UI 由风险标签决定 |
| `reason` | 字符串；`blocked`/`skipped` 必须有非空具体理由 |
| `evidence_ids` | 证据 ID 数组；`passed`/`failed` 必须非空 |

适用性规则：

- `review` 必须审查，不能禁用。
- `whitebox` 默认必须执行；`passed` 只接受 `execution` 证据。仅走读仍有执行缺口时填 `blocked`，附走读证据和阻碍原因；不能把走读登记为执行通过。
- 纯文案等无可执行逻辑，或低影响、逻辑清晰且经精准 Code Review 与独立覆盖审查确认无需另做白盒执行的小修，可用 `whitebox: {required:false,status:"skipped",reason:"具体不适用理由及审查依据"}`。状态流转、履约恢复、金额/权限算法等高风险路径不能因“小修”跳过。
- `external` 表示涉及真实外部系统写入/回调的关键入口：强制 API 校验，且仅接受 `real` 真实闭环证据；不能跳过或用 mock 冒充。不能执行时登记 `blocked`，交付保留缺口。
- `integration` 表示部署、配置、协议/序列化、消息或真实依赖边界必须验证：强制 API 校验。
- `ui` 表示行为必须在页面验证：强制 UI 校验，不能以白盒替代该页面证据。
- 同一用例引用多个场景时合并标签。漏打标签由独立覆盖审查负责发现。
- 无风险标签的 API/UI 也须明确决定执行或跳过；跳过须 `required:false,status:"skipped",reason`。

## 证据与独立覆盖审查

证据每项为 `{id,kind,reference,revision}`，执行证据增加 `method`。`revision` 与顶层 `revisions` 的键和值必须完全一致。

| `kind` | 可用于 | 应记录的内容 |
|---|---|---|
| `review` | 覆盖审查、Code Review；`blocked` 白盒的补充依据 | 审查角色、来源、具体路径/行号、差异与未决项 |
| `execution` | 白盒，非外部强制真机的 API/UI | 版本、环境、运行命令、断言、实际输出、结果；UI 可关联截图/抓包 |
| `real` | 外部推送真机闭环；API/UI | 入口、环境、时间、请求/响应、落库、第三方回执与核对结果 |

### 执行方式与阶段锚点

`method` 只用于 `execution`/`real`，记录实际执行方式。v2 用例的 `passed`/`failed` 阶段所引用的执行证据必须登记 `method`；阶段尚未启用时不阻断设计。

| method | 实际动作与边界 |
|---|---|
| `sql` | 查询或数据核验，不能单独证明页面或服务入口执行 |
| `unit` | 本地单元/白盒执行 |
| `mock` | 替身或模拟逻辑执行；不证明实际页面或服务入口已运行 |
| `api` | 实际服务 API 调用（HTTP/RPC/CLI API）；替身依赖范围在原证据注明 |
| `ui` | 实际页面操作与观察；使用前端 mock 时注明范围，不能由 SQL 或 mock 输出代替 |
| `integration` | 实际执行 DB/MQ/协议等集成边界，记录触发动作、请求与结果 |
| `third_party` | 获准的第三方闭环执行，保留入口、请求与回执 |

UI 阶段至少有一份 `method=ui` 的执行锚点；API 阶段至少有 `api`/`integration`/`third_party` 锚点。`external` 场景的 API 锚点限 `api`/`third_party`，并继续执行 `real` 证据要求。`whitebox` 只接受 `kind=execution`。`real` 方式仅允许 `api`/`ui`/`integration`/`third_party`。

`coverage_review` 允许：

```json
{"status":"pending"}
```

独立审查完成后填：`status:"passed"`、`reviewer`、`evidence`（至少一个 `review` 证据 ID）、`design_sha256`。设计人不能自审。

生成当前设计摘要：

```bash
python3 tools/go2aitest.py workflow --manifest .tmp/qa-workflow.json --print-design-hash
```

**先完成独立审查再填摘要，禁止为消除报错直接刷新摘要。** 摘要覆盖需求、设计人、版本基线、来源、场景、用例期望/映射、方法 `required` 及不适用理由。JSON 设计字段修改后原审批失效，必须重新审查。执行状态、运行证据列表和审查记录本身不进入摘要。

摘要**不读取引用文件的内容**。需求/契约/设计文档发生内容变化时，主 Agent 必须将 `coverage_review` 改回 `pending`，重评相关期望与用例并完成独立复审。

## 起步示例（刻意未完成）

```json
{
  "schema_version": 1,
  "requirement": "示例：外部订单恢复流程",
  "designer": "design-agent",
  "revisions": {"backend": "abcdef123456789"},
  "sources": [{"id":"SRC-1","reference":"source.md"}],
  "coverage_review": {"status":"pending"},
  "scenarios": [
    {"id":"SC-1","title":"在线物流下单成功后截单并重新审核",
     "source_ids":["SRC-1"],"applicable":true,"tags":["external"]}
  ],
  "cases": [
    {"id":"TC-1","title":"截单后重新下单恢复在线物流",
     "scenario_ids":["SC-1"],"source_ids":["SRC-1"],
     "expectation":"按独立规则验证截单前后模式、运单及再次审核的下单行为",
     "review":{"status":"pending"},
     "whitebox":{"status":"pending"},
     "api":{"status":"blocked","required":true,"reason":"尚无获准真机环境"},
     "ui":{"status":"pending"}}
  ],
  "evidence": []
}
```

校验器回归命令：

```bash
python3 -m unittest discover -s tests/qa_checks -p test_workflow_check.py -v
```
