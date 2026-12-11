---
name: qa-workflow
description: 需求测试的总调度：主控分派 Worker、逐阶段独立盲审 Reviewer、返工复审、统一提单与报告交付；覆盖设计、Code Review、白盒及按风险接口/页面验证。用于新需求开测、回归验证与测试流程编排；单次简单查数或线上排查不强制启动完整流程。
---

# 分阶段测试调度

统一测试范围、阶段交接与结论；具体方法调用阶段 Skill，业务差异调用专项 Skill。

## 前置契约

先读 [`AGENTS.md`](../../AGENTS.md) 及 [`quality-spec.md`](../../docs/zh/quality-spec.md)；高危模式按本轮风险选读 [`test-guardrails`](../test-guardrails/SKILL.md) 对应条目，不默认加载全部工具手册。对齐需求/官方契约、适用版本、被测仓库 commit、环境和授权；沿用已有信息，不重复向用户索取已提供的内容。小缺陷按影响范围裁剪执行。

新需求及后续回归从本流程开始。按 [系统认知契约](references/system-context.md) 定位本轮链路，独立业务期望必须先于实现核对；纯合成练习可声明 `isolated`，真实业务不能以此绕过。主 Agent 维护本地 `tests/workflows/<需求名>/workflow.json`（Git 忽略，不提交）；格式与证据规则见 [阶段清单契约](references/manifest.md)。新设计使用 [v2 设计契约](references/manifest-v2.md) 登记规则、失败风险、八维适用判断与结构化断言；v1 仅用于兼容历史记录。

## 标准流程

| 阶段 | 调用技能 | 交接条件 |
|---|---|---|
| 1. 需求分析与范围发散 | [qa-test-design](../qa-test-design/SKILL.md)（含 [PRD 评审](../qa-test-design/references/prd-review.md) 与业务建模） | 通读需求正文、截图标注、评论区及关联现网实现，挑出短需求真会做错的缺口，整理成纯文字、简短大白话、一事一评的评审草稿交用户确认（记入 `deliverables/requirements/<需求名>-需求分析.md`）；再从原始需求、官方契约与确认记录推导独立期望，展开入口、规则、状态、异常、逆向恢复及相邻业务，登记风险和待确认项。 |
| 2. 代码改动范围发散与早期 Code Review | [qa-system-understanding](../qa-system-understanding/SKILL.md) · [qa-code-review](../qa-code-review/SKILL.md) | 对比基线与被测版本，审查改动及相关调用链。确认新增或变化的入口、数据写入、异步动作、失败出口和受影响的存量调用方。在技术分析记录源码锚点、静态问题、待确认规则和建议验证点。 |
| 3. 用例设计与评审 | [qa-test-design](../qa-test-design/SKILL.md) | 合并需求与代码发现的场景，保留各自独有、冲突及裁剪项依据。按独立期望设计用例，确定实测路径与代表数据，回填 `system_context` 的用例关联，经独立漏测评审后定稿。 |
| 4. 用例执行 | [qa-whitebox](../qa-whitebox/SKILL.md) · [qa-api-test](../qa-api-test/SKILL.md) · [qa-ui-test](../qa-ui-test/SKILL.md) | 白盒执行安全断言；接口按鉴权、部署、序列化、DB/MQ、外部交互风险验证；逐项核对受影响的用户操作与页面展示（即使仅改后端，只要影响用户可见结果也须页面核对）。受阻写明停在哪一步及待验证范围，登记版本、实际结果与证据。 |
| 5. 测试报告交付 | [quality-spec §9](../../docs/zh/quality-spec.md#9-交付铁律) | 汇总需求与代码范围、用例覆盖、实际执行、缺陷处置与未验证项。Code Review 发现与运行结果各有证据，经独立复核与质量门禁检查后交付。 |

早期 Code Review 从实际差异起步，即使用例尚未定稿，也应追新增路径、公共调用方和失败分支。PRD 未说明的新增行为交回设计阶段，记录业务影响与待确认预期。源码足以确认的缺陷可在早期经独立复核后由主控按授权提单，与用例设计、环境复现并行推进。

### 场景与证据交接

1. 用例定稿时同时核对需求规则、代码影响路径和已确认缺陷的回归需求。每条适用路径与失败分支关联到可判定的用例，裁剪项有依据，待确认及证据缺口明确登记。
2. 独立评审者先读原始资料自行推导操作、状态转换与异常，再与作者矩阵比对。不能把作者的疑似答案当审查前提。单 Agent 时须从原文出发做一次反向检查并如实标明自审，不能冒称独立评审通过。
3. 用例绑定 `review`/`whitebox`/`api`/`ui` 的适用性、结果与证据。`external`、`integration`、`ui` 风险必须如实登记；白盒执行不能用走读记录替代，外部推送不能用离线 mock 替代。
4. 设计、代码或被测版本变化时重新评估受影响用例、覆盖评审与证据有效性；引用文档内容变化须人工将 `coverage_review` 改回 `pending`，不得将旧版本通过直接沿用到新版本。
5. 漏测评审与语义正确性不能靠 JSON 校验证明。机器门禁只检查已登记范围内的引用映射、证据类型和完成状态，不会替人确认业务契约含义。

### 主控、Worker 与 Reviewer

主 Agent 担任 Manager，使用运行时的多 Agent 工具创建子 Agent、分派任务并接收结果：

| 角色 | 负责什么 |
|---|---|
| Manager（主控） | 明确范围、来源、版本、授权和验收条件；派工、处理依赖与争议、合并总清单；统一提单和汇总最终报告 |
| Worker | 按阶段 Skill 执行系统认知、用例设计、代码审查、白盒、接口或页面验证；只写分配的产物，返回事实、证据、候选问题与未验证范围 |
| Reviewer | 从原始资料独立推导检查要点，再核作者产物；指出遗漏、错误期望、无效断言与证据不足，要求 Worker 补充分析、修改用例或实际补测，核原始输出后返回接受/需修改/受阻；不代改作者产物 |

默认配置为 Manager + 1 个 Worker + 1 个独立 Reviewer，按阶段复用角色；有隔离条件时可并行增加 Worker，高风险按业务规则、代码实现或执行证据增设专项 Reviewer。

1. **交代任务**：Manager 发出目标、原始来源、被测版本/环境、阶段 Skill、负责范围、允许写入的文件、验收条件和操作权限；不夹带“应该通过”的暗示；Worker 不直接改总清单或对外提单。
2. **独立盲审准备**：Reviewer 使用独立上下文；先只给原始资料、版本和阶段目标，让其自行列检查要点，再交作者产物。不能让同一 Agent 换名字自批。
3. **提交与审查**：Worker 返回产物、实际证据和缺口；Reviewer 按独立要点核验，每条意见写明编号、位置、依据、问题与具体改进要求。所有指定 Reviewer 接受且无阻断意见，Manager 才推进下一阶段。
4. **返工与重审**：Reviewer 要求补做时写明依据、触发数据、断言与取证要求；需要执行时不能只要求“完善文档”。Worker 实际执行后逐条返回命令/步骤、原始输出、结果与未验证范围。原 Reviewer 核实后关闭意见（默认最多三轮，仍不收敛则保留未决项并由 Manager 决策）。
5. **主控交付**：Worker 返回候选缺陷，Manager 核依据、去重并确认归属，经 Reviewer 审查后统一提单并汇总最终报告；事实准确的失败/待验证报告可以交付，不能为凑通过改判结果。

可直接用于运行时派工的提示模板：

```text
Worker：先读 AGENTS.md 和本阶段 Skill。目标/来源/版本/环境：<本轮资料>；范围：<入口、场景或模块>；只写：<文件>；验收条件/权限：<具体条件>。执行后返回产物、真实证据、候选问题及缺口；返工按意见编号逐条响应。总清单、提单和最终报告归 Manager。
Reviewer（第一步 · 盲审准备）：先读 AGENTS.md、本阶段 Skill 及 <原始来源与版本>；先不要读作者产物，独立列出本阶段应检查的规则、失败路径和证据要求，返回要点等待交接。
Reviewer（第二步 · 核验裁决）：按你的独立要点审 <作者本轮产物与证据>，不修改作者文件。返回接受/需修改/受阻；意见包含编号、位置、依据、问题和具体补做要求；缺执行证据时要求 Worker 补测并返回原始输出。复核时逐条核原意见、执行结果、反证与响应，指出剩余缺口。
```

### 串并行规则

- 需求范围分析可与代码差异的事实盘点并行；两侧范围和早期审查发现汇合后再定稿与独立评审，白盒断言在独立期望确定后执行。
- 不同模块 Review、隔离的白盒测试、数据和账号隔离的接口/页面场景可并行。子 Agent 只写分配的文件，由主 Agent 合并清单和报告。
- 同一订单的状态变更流转、共享数据修改、同一浏览器 Tab 及同一报告写入禁止并发冲突，必须顺序执行。

### 过程材料与 Git 边界

- **执行中**：探查脚本、原始扫描、抓包导出和中间转换放系统 `/tmp/` 或 `.tmp/`，用完清理。本地清单只引用必要证据；可复用既有分析或报告内的具体章节。
- **交付时**：主控在报告内写清关键期望、实际结果、复现步骤、版本与未验证范围。团队共享证据存放在持久可访问位置；仅本地留存时须在报告中标明“证据仅本地、尚未共享”并保留原件。
- **留存与清理**：每轮清单与必要证据集中放在 Git 忽略的 `tests/workflows/<需求名>/`；最终报告不能把 `.tmp/` 或 `/tmp/` 路径作为唯一证据来源。清理临时文件前核对引用路径无断链，不清理其他任务的文件。
- **提交时**：测试用例、测试报告、需求分析、技术分析属于正式交付物；可复用框架资产按 `AGENTS.md` §3 准入；`tests/workflows/` 下的每轮运行记录不入 Git。

### 阶段检查与交付命令

```bash
python3 tools/go2aitest.py gate --stage design --workflow-manifest tests/workflows/<需求名>/workflow.json
python3 tools/go2aitest.py gate --stage review --workflow-manifest tests/workflows/<需求名>/workflow.json
python3 tools/go2aitest.py gate --stage whitebox --workflow-manifest tests/workflows/<需求名>/workflow.json
python3 tools/go2aitest.py workflow --manifest tests/workflows/<需求名>/workflow.json --stage deliver
python3 tools/go2aitest.py gate --stage deliver --workflow-manifest tests/workflows/<需求名>/workflow.json --report-file deliverables/reports/<需求名>-测试报告.md [--opml deliverables/test_case/<需求名>-测试用例.opml]
```

阶段检查要求相应阶段完成；交付“不通过/待验证”事实时，可保留真实状态并运行不带 `--require-complete` 的 `workflow` 展示缺口，不得删掉失败用例凑通过。

## 踩过的坑

- 先查代码事实没有错，但判断实现是否正确及写断言时，必须使用独立业务期望。
- 把代码审查当白盒执行、把 OPML 格式校验通过当成覆盖完整：两者必须分别登记，不能互相代替。
- 把“接口/页面按需”当成任意省略：存在对应集成或 UI 风险时属于必需验证。

## 交付自检

- [ ] 场景到用例、来源、代码审查与实际执行证据可逐项追溯；不适用有明确依据。
- [ ] 各阶段作者、独立 Reviewer、当前版本裁决及返工响应完整；完成独立覆盖评审。
- [ ] 当前版本与清单基线一致；机器检查结果及能力边界已说明。
- [ ] 有未验证/失败项时未宣称全部通过；外部真机和授权限制未因并行或分阶段而放宽。

## 参考实现

[阶段清单契约](references/manifest.md) · [v2 设计契约](references/manifest-v2.md) · [workflow_check.py](../../tools/qa-checks/workflow_check.py)
