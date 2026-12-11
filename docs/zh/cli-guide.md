# CLI 与工具操作手册

仅在使用对应工具时查阅相应章节；质量判据见 [`quality-spec.md`](quality-spec.md)，权限与红线见 [`AGENTS.md`](../../AGENTS.md)。

## 1. 环境与依赖

- **基础依赖**：Python 3.9+（`tools/` 脚本保持兼容 Python 3.9）、Git。
- **浏览器实测可选依赖**：Node.js 18+（运行 `skills/browser-turbo`）、Chrome / Chromium。
- **一键初始化与环境体检**：

```bash
./scripts/bootstrap.sh                    # 检查环境与目录并运行自测
./scripts/bootstrap.sh --install-browser  # 安装 browser-turbo 依赖
./scripts/bootstrap.sh --link-global      # 可选：软链通用 browser-turbo 到全局 skills
./scripts/sync-repos.sh                   # 按 config/repos.local.json 克隆被测仓库至 repos/
./scripts/sync-repos.sh --update          # 对已有仓库执行只读 fetch --prune
```

## 2. 统一 CLI 入口（`tools/go2aitest.py`）

go2aitest 提供零第三方 Python 依赖的统一入口命令：

```bash
python3 tools/go2aitest.py --help
```

| 子命令 | 对应能力 | 核心工具脚本 |
|---|---|---|
| `gate` | 阶段门禁总控（preflight / design / review / whitebox / deliver） | `tools/qa-checks/qa_preflight.py` |
| `workflow` | Workflow Manifest v1/v2 校验与设计指纹生成 | `tools/qa-checks/workflow_check.py` |
| `atlas` | 只读词法源码索引构建、校验与检索 | `tools/qa-checks/source_atlas.py` |
| `report-lint` | 测试报告结构、缺陷计数、证据来源与表达检查 | `tools/qa-checks/report_lint.py` |
| `defect-lint` | 缺陷双层描述模板输出与草稿规范校验 | `tools/qa-checks/defect_lint.py` |
| `opml` | Markdown 转 OPML、重复标题检查、统计与缩进大纲 | `md2opml.py` / `opml_to_outline.py` |
| `eval` | 基于变异注入的 AI 测试设计能力评测 | `tools/qa-checks/quality_eval.py` |

## 3. 需求与口径对齐

在需求分析阶段阅读完整 PRD、截图标注、表格样式（注意删除线表示废弃条目）及已有评论，使用 [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) 生成简短纯文本评审草稿，经用户确认后再同步到团队文档或需求平台。

## 4. 源码导航与影响分析（`atlas`）

`source_atlas.py` 自动扫描 `repos/` 下的一层与两层 Git 仓库（支持 Go / TypeScript / JavaScript / Vue / Python / Java / Kotlin / Rust / Proto / SQL），提取符号、导入、数据表线索与路由片段，**不索引敏感配置文件与生成代码，且严格校验工作树 SHA-256 新鲜度**：

```bash
python3 tools/go2aitest.py atlas build --repos repos --output .tmp/system-atlas.json
python3 tools/go2aitest.py atlas query --index .tmp/system-atlas.json --query 'order approval' --limit 12
python3 tools/go2aitest.py atlas check --index .tmp/system-atlas.json
python3 tools/go2aitest.py atlas summary --index .tmp/system-atlas.json
```

## 5. 用例与 OPML 思维导图转换（`opml`）

测试用例以严格 5 层标题规范（`##` → `###` → `####` → `#####` → `###### 前置/步骤/预期` → `#######`）的 Markdown（`deliverables/test_case/<需求名>-测试用例.md`）作为默认主交付物（AI 执行以 `workflow.json` 为准），按需可一键转为通用 OPML 思维导图（导入 XMind / MindNode / FreeMind / 飞书思维笔记）并校验无冗余根节点：

```bash
python3 tools/go2aitest.py opml convert deliverables/test_case/demo-测试用例.md deliverables/test_case/demo-测试用例.opml
python3 tools/go2aitest.py opml check deliverables/test_case/demo-测试用例.opml
python3 tools/go2aitest.py opml stats deliverables/test_case/demo-测试用例.opml
python3 tools/go2aitest.py opml outline deliverables/test_case/demo-测试用例.opml -o .tmp/outline.txt
```

## 6. 页面实测管线（`browser-turbo`）

先读前端源码定位路由与选择器，再用 `turbo-run.js` 包装流水线以保证异常退出与空闲超时后自动回收浏览器资源：

```bash
node skills/browser-turbo/bin/turbo-run.js -- bash .tmp/ui-pipeline.sh
node skills/browser-turbo/bin/turbo-tree.js --tab "订单管理"
node skills/browser-turbo/bin/turbo-act.js --tab "订单管理" --actions '[{"fill":"input[name=code]","val":"ORD01"},{"click":"button:has-text(\"搜索\")"}]' --sniff
node skills/browser-turbo/bin/turbo-data.js --tab "订单管理" --limit 20
node skills/browser-turbo/bin/turbo-shot.js --tab "订单管理" --highlight ".error-cell" --label "金额未显示币种"
node skills/browser-turbo/bin/turbo-mock.js --tab "订单管理" --url-kw "/orders/list" --pad list 205 --duration 120
node skills/browser-turbo/bin/turbo-stop.js
node skills/browser-turbo/bin/turbo-status.js --check
```

## 7. 缺陷规范与报告质量检查（`defect-lint` & `report-lint`）

```bash
# 打印双层缺陷标准模板
python3 tools/go2aitest.py defect-lint template

# 校验缺陷草稿（拦截结构缺失、缺少来源标记、业务区泄露技术黑话）
python3 tools/go2aitest.py defect-lint validate-draft --desc-file .tmp/bug.md --title "【优惠券】【前端】..." --classification fe

# 校验测试报告（报告头、覆盖矩阵、缺陷计数一致、待真机跟进、AI 腔检查）
python3 tools/go2aitest.py report-lint deliverables/reports/xxx-测试报告.md
python3 tools/go2aitest.py report-lint deliverables/reports/xxx-测试报告.md --json
```

## 8. 阶段门禁（`gate` & `workflow`）

```bash
# 开测前版本对齐体检
python3 tools/go2aitest.py gate --stage preflight [--fetch]

# 逐阶段门禁校验（design / review / whitebox）
python3 tools/go2aitest.py gate --stage design --workflow-manifest tests/workflows/<需求名>/workflow.json
python3 tools/go2aitest.py gate --stage review --workflow-manifest tests/workflows/<需求名>/workflow.json
python3 tools/go2aitest.py gate --stage whitebox --workflow-manifest tests/workflows/<需求名>/workflow.json

# 计算设计指纹（仅在独立盲审通过后回填至 coverage_review.design_sha256）
python3 tools/go2aitest.py workflow --manifest tests/workflows/<需求名>/workflow.json --print-design-hash

# 交付前全量门禁（--opml 在导出思维导图时传入校验）
python3 tools/go2aitest.py gate --stage deliver \
  --workflow-manifest tests/workflows/<需求名>/workflow.json \
  --report-file deliverables/reports/<需求名>-测试报告.md \
  [--opml deliverables/test_case/<需求名>-测试用例.opml]
```

## 9. 能力评测与框架回归（`eval` & `make audit`）

```bash
python3 tools/go2aitest.py eval --candidate evals/inventory_sync/baseline-design.json
python3 -m unittest discover -s tests/qa_checks -p 'test_*.py' -v
make audit
```
