---
name: qa-init
description: 一句话交互式工作区初始化与环境就绪引导 SOP。触发词包括 初始化、init、setup、配置环境、首次上手。引导用户完成运行体检、语言包选择、被测仓库只读挂载（含密钥安全落盘）、浏览器引擎按需安装，并输出可直接开测的就绪清单。
---

# 工作区一键初始化引导（qa-init）

> **定位一句话**：把“刚 clone 完仓库的新用户”在 5 步对话内带到所有目录、仓库、语言包与工具可运行状态，避免用户自己翻文档找配置。

## 前置契约

- 进入本技能即默认执行面向人类友好的短步骤交互：每次只问尚未自动探测到、且必须由用户决定的问题，能自动体检的内容先跑完再汇报结果。
- 严格遵守 `AGENTS.md` §4 红线（`repos/` 只读、凭据绝不入库或写入明文 JSON/URL/日志）。

## 标准流程（5 步闭环）

### 1. 运行时与基础自检
先自动执行以下命令检查 Python 3.9+、Git、Node.js（可选）及工作区目录，并跑通过单元测试：
```bash
./scripts/bootstrap.sh
```
向用户简洁汇报体检结果（哪几项已就绪、是否缺 Node/Chrome）。

### 2. 确认唯一激活语言包
根据当前根目录 `AGENTS.md`（默认英文 `docs/en/`）询问用户偏好：
- 保持默认英文规则包（Agent 指令遵循稳、Token 更省）；或
- 切换为全中文规则包：确认后执行 `cp docs/zh/AGENTS.zh-CN.md AGENTS.md`（仅当用户明确同意或主动要求全中文时覆盖）。

### 3. 被测仓库只读挂载与凭证初始化
先探测 `repos/` 现有目录/软链、`config/repos.local.json` 以及本机 SSH / `gh auth` / OS Credential Helper：
- **本机已有仓库**：引导用户提供本地路径，确认后软链至 `repos/<service-name>`（零密钥）。
- **需从远端拉取**：请用户提供仓库地址（及分支），若无现成 SSH/`gh auth` 则可接收**只读访问令牌（PAT）**：
  1. 将令牌仅存入 OS Credential Helper 或 Git 忽略的 `.env`（由 `auth_env` 引用），绝不写入 `config/repos.local.json`、`.git/config` URL 或命令行日志；
  2. 生成纯净清单到 `config/repos.local.json`（格式参照 `config/repos.example.json`）；
  3. 加载 `.env`（如有）并运行 `./scripts/sync-repos.sh` 克隆并确认就绪（后续同步更新使用 `--update`）。
- 用户暂时只想试用框架示例也可跳过本步，先用 `examples/sample-workflow/` 演示。

### 4. 按需安装浏览器页面实测依赖
询问用户本阶段是否需要做 Web UI 端到端实测（`qa-ui-test` / `browser-turbo`）：
- 需要且本地已装 Node.js 18+ + Chrome/Chromium：运行 `./scripts/bootstrap.sh --install-browser` 安装 Puppeteer-Core 依赖；
- 纯接口/白盒/代码审查团队：明确标注跳过，后续随时再补装。

### 5. 输出就绪清单与开测示例指令
按以下固定清单回复用户：
1. **环境状态**：Python / Git / Node / 单元测试通过数；
2. **激活语言包**：`docs/en/` 或 `docs/zh/`；
3. **已挂载仓库**：`repos/` 下的目录列表与只读状态；
4. **浏览器实测**：已就绪 / 暂未安装；
5. **立即可复制的下一步指令**（示例：*“请按 go2aitest 流程审查 `specs/xxx.md` 对应的 `repos/xxx` 改动并完成测试设计”*）。

## 踩过的坑（Pitfalls）

- **明文 Token 写进配置文件**：绝对不要把用户聊天里发来的 PAT 写进 `config/repos.local.json` 的 `url` 字段；`sync-repos.sh` 会直接拦截含凭据 URL。
- **初始化强行全套安装**：用户只需要跑接口或白盒时强行装浏览器依赖会拖慢首次体验；先问清楚按需安装。
- **同时加载双语规范**：切到中文或保留英文后，仅读取单一激活包，避免把 `docs/en/` 与 `docs/zh/` 一起塞进上下文。

## 交付自检

- [ ] 已运行 `./scripts/bootstrap.sh` 且单元测试全部通过。
- [ ] 已确定单一激活语言包，且未同时加载双语规范。
- [ ] 用户提供的任何仓库密钥仅存在于系统 Credential Helper 或 `.env`（gitignored），`config/repos.local.json` 与 `.git/config` 均无明文密钥。
- [ ] 若配置了 `config/repos.local.json`，已运行 `./scripts/sync-repos.sh` 并核实 `repos/` 目录内容。
- [ ] 已向用户输出环境就绪清单与可直接开测的示例指令。
