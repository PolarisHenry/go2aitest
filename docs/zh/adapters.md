# 团队工具链适配指南（Adapters）

go2aitest 的核心引擎（`tools/go2aitest.py`、`quality-spec.md`、`qa-workflow`、`browser-turbo`、`evals/`）完全零厂商绑定。团队可以通过轻量级 Skill 或封装脚本，将现有的数据库只读 CLI、日志检索工具、文档系统与缺陷跟踪平台无缝接入工作区。

---

## 1. 缺陷跟踪系统（GitHub Issues / Jira / Linear / 飞书项目）

go2aitest 的 [`defect_lint.py`](../../tools/qa-checks/defect_lint.py) 在提交前强制校验双层结构（`### 业务描述` + `### 技术分析`）与业务大白话规范。校验通过后，可直接管道对接团队工单 CLI：

### GitHub Issues（`gh`）
```bash
python3 tools/go2aitest.py defect-lint validate-draft \
  --desc-file .tmp/bug.md \
  --title "【优惠券】【前端】批量核销超过上限时未拦截且缺少错误提示" \
  --classification fe && \
gh issue create \
  --title "【优惠券】【前端】批量核销超过上限时未拦截且缺少错误提示" \
  --body-file .tmp/bug.md \
  --label "bug,P1,frontend"
```

### Jira / Linear / 飞书项目 / 自研工单系统
1. 先运行 `python3 tools/go2aitest.py defect-lint validate-draft --desc-file .tmp/bug.md --json` 做结构预检；
2. 将平台 API 或 CLI 调用封装到 `tools/adapters/` 或专属 Skill 中（个人凭据仅存放在环境变量或 Git 忽略的 `config/*.local.json`）；
3. 创建成功后，将工单链接填入测试报告缺陷表；[`report_lint.py`](../../tools/qa-checks/report_lint.py) 原生识别 GitHub、GitLab、Jira（`/browse/PROJ-123`）、Linear 及通用 HTTPS 工单链接。

---

## 2. 数据库与服务日志只读适配

`qa-api-test` 与 `online-issue-triage` 中对数据库和日志的取证，可按团队技术栈接入对应只读包装：
- **只读数据库 CLI**：新增项目 Skill（如 `skills/db-readonly/SKILL.md`）记录 `psql`/`mysql`/`sqlite3` 或只读代理查询命令，并显式写入 `AGENTS.md` 红线 7（需求测试与回归期间禁止查询生产库）。
- **日志 / Trace CLI**：封装 `kubectl logs`、`aws logs`、Loki、Datadog 或 OpenTelemetry 查询，要求必带时间窗（`--since`）与条数限制（`--limit`），遵守防暴力测试护栏。

---

## 3. 需求文档（PRD / Spec）的 4 种输入来源

go2aitest 不绑定特定文档平台，按以下任意方式提供需求即可进入 [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) 与 `qa-test-design` 阶段：

| 来源类型 | 典型形态 | 推荐接入与读取要点 |
|---|---|---|
| **本地文件 / 对话输入** | `.md` / `.txt` / 导出文档 / 对话粘贴 | 直接在工作目录放入文档路径或贴给 AI，自动归入当前测试任务上下文 |
| **源码仓内规格与 Issue/PR** | `repos/*/docs/`、ADR、`gh issue/pr view` | 让 AI 结合被测代码库变更记录（PR/Commit Diff）同步提取验收标准 |
| **在线协作文档工具** | Notion / Confluence / Google Docs / 飞书文档 | 在项目本地绑定对应 MCP Server 或 CLI；读取时强制检查**内嵌截图、表格样式（如删除线代表废弃规则）与未解决评论**，再推导 `workflow.json` 中的 `design.rules` |
| **一句话简短需求** | 一两句口头描述或缺陷复现说明 | 自动走 [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) 反向追问与假设清单，将隐性边界条件先给产品确认再写用例 |

---

## 4. 被测仓库同步与密钥维护（含 AI 自动初始化）

被测代码统一挂载在 `repos/`，按以下优先级选择最稳妥的认证与同步方式：

1. **本机已有仓库直接软链（零密钥）**：`ln -s /path/to/your/service repos/service-name`（适合日常开发机，`go2aitest` 对 `repos/` 全程只读）。
2. **SSH Key / `gh auth` / 系统凭证管理器**：已在当前主机配置 SSH 公钥或 `git credential.helper`（如 macOS Keychain）时，无需额外导出环境变量。
3. **受控只读 PAT + 清单同步**：复制 [`config/repos.example.json`](../../config/repos.example.json) 为 `config/repos.local.json`（已被 `.gitignore` 忽略），配置 `name`、`url`、`branch` 与环境变量名 `auth_env`（例如 `"GIT_READ_TOKEN"`），然后运行：

```bash
./scripts/sync-repos.sh           # 首次克隆缺失仓库到 repos/
./scripts/sync-repos.sh --update  # 对已有仓库执行只读 git fetch --prune，不覆盖工作区
```

- **密钥存储边界**：访问令牌必须且仅能保存在环境变量、Gitignored 的 `.env` 或系统 Credential Helper 中；`config/repos.local.json`、Git Remote URL 与终端日志中只保存纯净的仓库地址与环境变量名。
- **最小权限原则**：用于 AI 测试同步的令牌建议仅授予对应仓库的 **只读权限（Read-only）**，并设置定期轮换周期。

### AI-Native 初始化协议（对话中提供仓库地址或令牌时）

当用户在初始化或对话中直接给出仓库 URL、分支或只读访问令牌时，AI 按以下顺序自动完成判断与配置，无需人工手改脚本：

1. **先探测本地状态**：检查 `repos/` 下是否已存在同名目录或软链，同时检查本机 SSH/`gh auth`/OS Credential Helper 是否已具备拉取权限（若已就绪则优先复用）。
2. **安全落盘凭证**：若需要配置用户提供的只读令牌，将其写入系统 Git Credential Helper 或根目录 `.env`（已被 `.gitignore` 忽略）中的对应环境变量（如 `GIT_READ_TOKEN`），避免将明文密钥写入任何 JSON 配置或 `.git/config`。
3. **生成清单并执行同步**：把纯净的仓库清单写入 `config/repos.local.json`（格式参照 `config/repos.example.json`），加载 `.env`（如有）并调用 `./scripts/sync-repos.sh` 验证克隆成功，向用户确认 `repos/` 下可用仓库列表。

---

## 5. 新增团队专属领域 Skill

1. 复制 [`examples/custom-skill-template/SKILL.md`](../../examples/custom-skill-template/SKILL.md) 到 `skills/<your-domain-skill>/SKILL.md`；
2. 沿用 go2aitest 统一结构：**定位一句话 → 前置契约 → 标准流程 → 踩过的坑 → 交付自检**；
3. 在 [`skills/README.md`](../../skills/README.md) 登记一行，并在 [`AGENTS.md`](../../AGENTS.md) §1 添加路由；
4. 严禁将企业内部域名、测试 IP、账号映射或 API Token 提交入库（`.gitignore` 已默认排除 `config/*.local.json` 与 `.env*`）。
