---
name: qa-system-understanding
description: 从 repos 源码建立系统业务链路、入口到数据及异步的调用图与本次变更影响分析，并校验基线版本与源文件 SHA-256 新鲜度。用于新需求设计前、跨模块回归、系统架构认知和业务链路分析；源码只说明当前实现，不替代独立需求期望，不运行外部服务或改业务库。
---

# 系统认知与影响分析

让 AI 知道“系统在做什么、本次改动经过哪里、谁会受影响”，再设计测试。

## 前置契约

读 [`AGENTS.md`](../../AGENTS.md) 和 [质量原则](../../docs/zh/quality-spec.md#2-核心原则)。复用本轮来源/环境/版本；只读 `repos/`，不查生产、不调用外部平台、不启动业务测试。进入子仓库先读其说明文档；不整读生成代码（如 `*.pb.go`），优先读接口契约（如 `.proto` / OpenAPI）。旧系统大纲只作导航，必须核验当前源码，不把历史结论当当前事实。

## 标准流程

1. **确定独立业务目标**：从当前需求/官方契约列角色、目标、关键规则、失败后果及未知项。先建立正确性依据；随后读源码补充结构和影响，不从实现抄期望。
2. **定位系统范围**：核对各相关仓库 HEAD、工作树与部署版本。检查依赖锁定（`go.work`、`go.mod`、`package.json`、`pyproject.toml` 等），不能默认本地同名库就是运行时依赖；同一模块的多份 checkout 分别登记，不可混用。
3. **建立源码导航**：需要跨仓搜索时运行 `tools/go2aitest.py atlas build/query`；只用于候选定位，查询截断时缩小范围继续。每个候选回到源码核对调用、条件与数据；词法导入关系不等于调用关系，路由片段不等于完整 URL。
4. **还原本次业务链路**：每条路径记录真实页面/批量/导入/任务/回调入口 → 鉴权与配置 → 共享服务 → 存储/分表/事务 → 消息/第三方 → 结果回写 → 消费方。记录函数、行号、关键条件、实体身份、前后状态、字段保留/清理/恢复及异步完成判据。未找到的环节明确断开，不凭名称连线。
5. **从消费方反查影响**：搜索改动字段/枚举/公共方法全部读写点，区分列表、详情、筛选、汇总、导出与异步任务；检查角色/租户隔离、幂等键、时区/金额单位、历史数据与升级兼容。状态有多套（内部状态、外部状态、展示状态）时分别建表，不把 Tab 编号当业务状态。
6. **反向推演与回归选择**：对本次支持路径检查首次成功、失败/部分成功、恢复与逆向再正向、重复/旧消息/并发、缺配置/冷启动。每个影响链路关联用例 ID；共享逻辑的存量业务同样判影响，排除有依据。小修可只追一条相关链。
7. **交付与复核**：写 `deliverables/tech_analysis/<需求名>-系统影响分析.md`，清单登记 `system_context` 及源码 SHA-256。独立审阅从入口与消费方双向核对，不依作者摘要确认；真实未解影响记 `unresolved`。代码/需求改变重新读取与评审，不能仅刷新 hash。

## 本地工具

```bash
python3 tools/go2aitest.py atlas build --repos repos --output .tmp/system-atlas.json
python3 tools/go2aitest.py atlas query --index .tmp/system-atlas.json --query 'order approval' --limit 12
python3 tools/go2aitest.py atlas check --index .tmp/system-atlas.json
python3 tools/go2aitest.py gate --stage design --workflow-manifest tests/workflows/<需求名>/workflow.json
```

索引是可重建缓存，不提交，用完删除本任务生成的缓存文件。

## 踩过的坑（Pitfalls）

- 后端入队成功不等于外部系统接受成功；消费函数返回 `nil`/成功码不一定代表业务处理成功。
- 同一 HEAD 仍可能有未提交改动；工作树源码摘要变化，旧走读和评审即失效。
- 本地配置/依赖与部署不一致时，只能说明本地实现，不能声称覆盖部署行为；不读取或索引凭据值。
- 追溯代码修改人或对比提测分支 diff 前，先确认非浅克隆边界（`git rev-parse --is-shallow-repository`）；遇到合并机器人提交，用 `git log -L` 或 `git log <merge>^1..<merge>^2` 展开查真实作者。
- 隔离练习模式（`isolated`）仍必须校验 `unresolved`，不能用提前返回吞掉已知缺口。
- 已经 dirty 的工作树再次改动时 `dirty` 仍为 true；索引构建和清单验证依赖文件内容 SHA-256 而不是只看 HEAD。

## 交付自检（机器可检）

- `system_context` 的每个仓库对应当前基线，每个源码锚点存在且 SHA-256 与行号有效。
- 每例关联至少一条影响链，未追到的关键环节保留 `unresolved`；工具仅校引用，不证明链条语义完整。
- 独立业务规则与代码事实分别记录；未实测/未复核部署的边界明确。
- 来源与代码引用可点击，业务库未改动，临时索引用完清理。

## 参考实现

[清单系统认知契约](../qa-workflow/references/system-context.md) · [能力评测](../../evals/README.md)
