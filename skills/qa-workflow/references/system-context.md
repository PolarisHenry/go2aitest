新业务工作流在 v2 清单中增加 `system_context`。`gate` 的 `design`/`review`/`whitebox`/`deliver` 均要求它；旧清单可以直接用 `workflow` 复核，但这不表示满足新标准。该契约记录实现与影响，不替代 `sources` 中的独立期望。

## 仓库模式（`repository`）

```json
{
  "mode": "repository",
  "reference": "../../../deliverables/tech_analysis/本需求-系统影响分析.md",
  "repository_paths": {"backend": "../../../repos/backend/api_service"},
  "anchors": [{"id": "CODE-1", "repo": "backend", "path": "handlers/order.go", "line": 50, "sha256": "替换为实际文件的64位sha256"}],
  "flows": [{"id": "FLOW-1", "entry": "真实业务入口及权限", "anchor_ids": ["CODE-1"], "consumer": "真实下游/读取方及结果观察点", "case_ids": ["TC-1"]}],
  "unresolved": []
}
```

- `reference` 沿用清单引用解析：本地文件相对 `workflow.json` 目录。源文件 `path` 相对 `repository_paths` 中对应仓库根目录，不允许越界或直接符号链接。
- `repository_paths` 键必须与 `revisions` 完全一致；读取实际本地 Git HEAD 与基线比较，允许短 commit 前缀。部署物仍需人工核对。
- `anchors` 每项 `id` 全局唯一；仓库名必须有效，源码文件非空且 `line` 在范围内，`sha256` 与当前完整文件一致（可用 `shasum -a 256 <文件>` 或 `sha256sum` 取值）。每个基线仓库至少一个锚点。
- `flows` 每项 `id`、`entry`、`consumer` 非空，`anchor_ids` 与 `case_ids` 均为非空有效引用；每条用例至少关联一条影响链。
- `unresolved` 为字符串数组；未确认的关键链路有任何一项就保持 `pending`。
- 设计摘要包含 `system_context`；相关源码 hash 变化，即使 HEAD 不变也保留缺口，需要重新读取并复审。

## 隔离练习模式（`isolated`）

纯本地教学/能力评测且没有真实业务仓库依赖时，允许 `{"mode":"isolated","reference":"spec.md","reason":"明确说明只是合成练习"}`。此模式不能携带 `repository_paths`/`anchors`/`flows`，不能用于真实业务需求跳过系统认知。模式选择由独立评审核对。

源码检查只读，不运行服务、不构建、不查库、不联网。目录存在、hash 一致并不证明业务理解正确或全部依赖已找全；仍须按 `qa-system-understanding` 做实际走读与评审。
