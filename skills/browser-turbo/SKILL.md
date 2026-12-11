---
name: browser-turbo
description: 高性能浏览器自动化与前端页面实测技能（Browser Turbo）。当用户或任务要求“页面实测、UI测试、浏览器测试、网页交互、前端界面验证、表单操作、表格数据提取、缺陷截图标红、问题高亮、browser-turbo”时使用此技能。支持秒级语义元素提取（turbo-tree）、批量表单与点击动作流水线（turbo-act）、接口响应拦截改写（turbo-mock）、带红框与徽标的缺陷实测截图（turbo-shot），解决传统浏览器工具速度慢、DOM 过大、识别卡顿的痛点。
---

# Browser Turbo (高速浏览器自动化与数据交互)

专门解决 AI 在网页自动化中**“点得慢、页面大、识别卡、逐步操作往返多”**的核心痛点。

相较于传统逐步截图或全量 DOM 模式，`browser-turbo` 将交互速度提升 **5~10 倍**，并将 Token 消耗显著降低。

---

## 黄金法则（Mandatory Best Practices）

1. **源码定锚先行（Code-First，严禁黑盒盲测）**：
   - 若有被测前端工程（如 `repos/frontend/<app>`），测试前**按被测版本只读核对源码**（路由、视图组件、表单绑定、表格字段、枚举字典与条件分支）；
   - 从源码直接提炼精确选择器与数据结构，不在编译后的复杂 DOM 树中盲猜。
2. **全屏原生视口保护（Native Display Protection）**：
   - 所有浏览器连接与脚本使用 `defaultViewport: null`，严禁重设视口尺寸导致页面缩小留白，始终保持 100% 原生自适应。
3. **批量流水线执行（Pipeline Execution）**：
   - 将已确定的填表、选择和点击合并执行。下一步取决于弹窗、跳转或异步加载时，先读页面结果，再继续操作。
4. **双通道分流与降维优先（API-First for Data Query）**：
   - **数据查询与列表统计**：优先借用当前已登录页面的 Cookie/Token，使用 `turbo-api.js` 直拉后台接口，百毫秒直取结构化 JSON，避免翻页与 DOM 损耗；
   - **页面交互与缺陷实测**：使用 `turbo-act.js` 操作页面控件。动作失败时流水线会停止并返回非零退出码，按已完成步骤检查现场。按用例核对操作后结果，界面缺陷使用 `turbo-shot.js` 或 `turbo-shot-elegant.py` 标红取证。
5. **多子 Agent 专属标签页并发隔离（Multi-Agent Tab Isolation）**：
   - 互不依赖的独立测试用例/场景，**推荐派发 Sub-Agent 并行执行**（并发上限 3~4 个）；
   - 每个 Sub-Agent 启动时开辟专属 Tab：`turbo-tab.js open --url <URL> --json` 获取专属 `targetId`；
   - 实测中所有工具调用携带 `--target <targetId>`，实现零冲突独立实测；
   - 用例完成取证后，调用 `turbo-tab.js close --target <targetId>` 释放内存。

---

## 核心命令与用法

所有命令均位于 `{baseDir}/bin/` 下。

### 生命周期与自动回收

- **整段可执行任务必须用 `turbo-run.js` 包装**。子命令继承任务标识，任务成功、失败或收到 SIGINT/SIGTERM 后自动清理本任务创建的 Tab；最后一个任务退出时关闭专用 Chrome 并验证进程退出，保留子命令退出码。
- **并发任务各自运行包装器**，各有独立任务标识与 Tab。尚有其他任务/命令占用时，只释放自己的 Tab，不关闭共享实例；禁止并发任务绕过包装器直接长期复用实例。
- **多轮 Agent 操作没有统一子进程可包装时**，本轮页面操作完成后显式执行 `turbo-stop.js`；有其他占用时会拒绝关闭。`turbo-status.js --check` 可检查遗漏。
- **空闲兜底自动执行**：公共连接入口和启动命令会拉起回收进程。没有任务/命令占用且连续 120 秒未使用时，自动关闭实例；`--idle-timeout <秒>` 可配置。网页自己的轮询、动画与 CPU 活动不算工具操作，不会延长空闲时间。
- 只操作专用 `user-data-dir` 对应的 Chrome 及其子进程，不按端口批量杀进程。专用配置和登录态保留，`--profile` 仅在首次建立配置时复制个人配置。

```bash
# 将整段流水线包装为任务：脚本里照常调用 turbo-* 命令
node {baseDir}/bin/turbo-run.js -- bash .tmp/ui-pipeline.sh
node {baseDir}/bin/turbo-start.js --idle-timeout 120
node {baseDir}/bin/turbo-status.js          # 只读状态，不会启动 Chrome
node {baseDir}/bin/turbo-status.js --check  # 无任务占用但仍运行/缺少回收进程时返回非 0
node {baseDir}/bin/turbo-stop.js            # 正常退出并核对；有活跃占用时拒绝
```

回归测试：`python3 tests/browser_turbo/lifecycle_test.py`（仓库根目录运行，使用随机本地端口、独立临时配置和本地页面）。
运行登记放在 `~/.cache/browser-turbo-runtime/`，与浏览器登录配置分开。隔离运行可设置 `CHROME_DEBUG_URL`、`BROWSER_TURBO_PROFILE_DIR`、`BROWSER_TURBO_RUNTIME_DIR`；远程端点不自动启动或关闭。

### 1. 启动、切换模式与复用已登录 Chrome

默认采用**静默无头模式（`headless=new`）**，启动快、不弹窗抢占焦点；当需要查看界面时，随时传 `--headful` 即可平滑切换。

```bash
{baseDir}/bin/turbo-start.js                        # 默认：无头静默启动（或复用）
{baseDir}/bin/turbo-start.js --profile              # 首次复制个人配置，已有专用配置保留并复用
{baseDir}/bin/turbo-start.js --profile --headful    # 启动/切换带 GUI 窗口的 Chrome
{baseDir}/bin/turbo-start.js --restart              # 无其他任务占用时重启专用实例
{baseDir}/bin/turbo-stop.js                         # 无活跃占用时停止专用实例并验证退出
```

### 2. 提取极速语义交互树（取代慢速全量 DOM / 截图）

针对当前业务页面，秒级提取出**可见且可操作的输入框与按钮**（体积仅 1~2KB）：

```bash
{baseDir}/bin/turbo-tree.js                         # 自动锁定当前业务标签页
{baseDir}/bin/turbo-tree.js --tab "订单管理"         # 按标题或 URL 模糊匹配指定标签页
{baseDir}/bin/turbo-tree.js --tab "订单管理" --json  # 输出结构化 JSON
```

输出包含元素编号 `[#1]`、`[#2]`、输入框标签名、占位符 placeholder、当前值、按钮文本与 CSS 选择器。

### 3. 一次性批量执行动作流水线与动作抓包

一条命令完成整套表单填写、选择与提交，原生触发 Vue/React 的 `input` / `change` / `blur` 事件：

```bash
{baseDir}/bin/turbo-act.js --tab "订单管理" --actions '[
  {"fill": "[placeholder=\"归属年月\"]", "val": "2026-09"},
  {"click": "button:has-text(\"搜索\")"},
  {"wait": 800}
]'
# 动作即抓包：点击的同时自动捕获后端接口回包
{baseDir}/bin/turbo-act.js --tab "产品列表" --actions '[{"click": "button:has-text(\"搜索\")"}]' --sniff
{baseDir}/bin/turbo-act.js --tab "产品列表" --actions '[{"click": "button:has-text(\"搜索\")"}]' --sniff --sniff-out .tmp/resp.json
```

支持的动作：
- `{"fill": "选择器", "val": "内容"}`：填充输入框（兼容受控组件双向绑定）
- `{"click": "选择器"}`：点击元素（支持标准选择器、复合类名及 `:has-text("...")`）
- `{"select": "选择器", "val": "选项值"}`：下拉选择
- `{"wait": 1000}`：等待毫秒数

### 4. 结构化表格 / 列表秒级提取

将 SPA 表格（Element Plus / Ant Design / 原生 Table）秒级抽取为 Markdown 表格或 JSON，自动清洗固定列造成的文字重叠：

```bash
{baseDir}/bin/turbo-data.js --tab "订单管理"             # 默认提取前 20 行 Markdown 表格
{baseDir}/bin/turbo-data.js --tab "订单管理" --limit 50  # 提取前 50 行
{baseDir}/bin/turbo-data.js --tab "订单管理" --json      # 输出 JSON
```

### 5. 截图与重点位置高亮标注（缺陷取证专用）

截取当前页面视口或长图，并支持针对目标元素绘制**红框 + 业务人话旁注**（遵循 `docs/zh/quality-spec.md` §8.4）：

```bash
{baseDir}/bin/turbo-shot.js --tab "订单管理"                                      # 基础视口截图
{baseDir}/bin/turbo-shot.js --tab "订单管理" --highlight 'button:has-text("搜索")' --label "缺少搜索按钮"
{baseDir}/bin/turbo-shot.js --tab "订单管理" --full                              # 全页面长截图
```

**缺陷截图铁律**：
- 旁注只写业务人话（如“选品列表为空”），**绝不能把 CSS 选择器 / `#el-id` 画到图上**；不传 `--label` 时只画红框。
- 纯红框（`#e60012` 3px），无发光、无半透明填充，保留浏览器真实渲染；严禁自绘标题卡再截图。
- 交付级精准截图推荐使用 `python3 {baseDir}/bin/turbo-shot-elegant.py --target <ID> --label "中文短旁注" --expect "Toast关键词" --actions '<act JSON>' --out .tmp/x.png`，内置红框占比与视口边界自检。

### 6. 页面上下文直接调后台接口（0 UI 渲染损耗）

借用当前页面已登录的 Cookie / Token，在页面上下文内直接发送 `fetch` 请求调后台 API：

```bash
{baseDir}/bin/turbo-api.js --tab "订单管理" --url "/api/orders/list?page=1&size=20"
```

### 7. 极速执行自定义 JS

在指定的业务标签页中直接执行单表达式 JS 或 IIFE：

```bash
{baseDir}/bin/turbo-eval.js --tab "订单管理" 'document.title'
{baseDir}/bin/turbo-eval.js --tab "订单管理" '(()=>{ return localStorage.length; })()'
```

### 8. 多子 Agent 专属标签页管理（并发隔离）

```bash
{baseDir}/bin/turbo-tab.js open --url "http://localhost:3000/products" --json  # 开辟专属 Tab，获取 targetId
{baseDir}/bin/turbo-tab.js list                                                # 列出所有标签页与 Target ID
{baseDir}/bin/turbo-tab.js close --target "<targetId>"                         # 测毕关闭并释放内存
```

### 9. 接口拦截与响应改写（`turbo-mock`）——前端边界实测主力手段

**为什么是一线手段**：前端大量边界分支（超限拦截、空列表、异常状态、字段缺失、枚举越界）靠测试库数据往往难以构造。`turbo-mock` 在**浏览器侧**改写真实回包，既能逼出前端分支，又**不污染测试库数据**（注意它只证明前端在指定回包下的行为，不能替代真实后端验证）。

```bash
# 前台占住拦截（另开终端触发页面动作），--duration 到点自动释放
node {baseDir}/bin/turbo-mock.js --tab "订单列表" --url-kw "/orders/list" --pad list 205 --verbose --duration 120
# 触发页面重新取数并实测
node {baseDir}/bin/turbo-act.js --tab "订单列表" --actions '[{"click":".tab-item:has-text(\"待审核\")"},{"wait":2000}]'
```

| 参数 | 用途 | 典型场景 |
|---|---|---|
| `--pad <path> <N>` | 把该路径数组补到 N 条（复制行并重生成主键，同步计数） | 测「>200 单拦截」「分页边界」 |
| `--empty <path>` | 把数组清空 | 测「空列表/空结果」分支 |
| `--drop <path>` | 删除某字段 | 测「字段缺失时的降级展示」 |
| `--set <path=value>` | 改写标量，支持 `list[0].status` 下标 | 测「异常状态」或接口报错前端提示 |
| `--status <code>` | 强制 HTTP 状态码 | 测 401/404/500 兜底提示 |
| `--times <n>` / `--duration <sec>` | 只改前 n 次 / 保持多少秒 | 控制拦截影响范围 |

---

## 踩过的坑（Pitfalls）

- **固定列表格的双份 DOM**：Element Plus / Ant Design 表格有 `fixed` 列时，会渲染主表与固定列副本两份 DOM，直接 `querySelectorAll('tbody tr button')` 会拿到双份按钮并点到副本（返回 clicked 但事件未触发）。必须先用 `offsetParent !== null` 过滤可见元素，并在点击后验证真实功能结果（回写、请求、弹窗）。
- **turbo-mock 收尾必须用 Ctrl+C 而不是 `kill -9`**：`SIGKILL` 不会执行 `setRequestInterception(false)`，可能导致后续请求挂起；同时工具已内置 CORS 头补齐与副本行主键重生成。
- **截图自检与清场**：交付级截图必须程序自检旁注不越界、红框占比合理；隐藏 Toast 时用 `style.display='none'`，不要 `remove()` 框架 Toast 容器节点。
- **`turbo-eval` 只接受单表达式**：多语句逻辑必须包一层 IIFE `(()=>{ ... })()`。
- **无头模式下日期弹层 `rect=0x0`**：部分组件库日期面板未展开时宽高为 0，优先用 `fill` 触发 `input/change/blur`。
- **后台 Tab 冻结 `requestAnimationFrame`**：非激活 Tab 中 `waitForFunction` 默认 rAF 轮询会超时，改用 `polling: 'mutation'` 或显式轮询。
- **自定义上传组件无 `input[type=file]`**：先挂 `page.waitForFileChooser()` 再点击上传按钮，通过 `fc.accept([path])` 提交。
- **跨会话浏览器实例残留**：严禁使用 `pkill` 杀共享浏览器，也不要把 `disconnect()` 当关闭；使用 `turbo-run.js` 包装或 `turbo-stop.js` 收尾，并跑 `turbo-status.js --check` 自检。
- **测错部署版本**：启动页面实测前先核对环境构建版本与待测 commit 一致。

---

## 交付自检（机器可检）

- [ ] 每个页面实测缺陷都有标红截图落 `.tmp/` 或持久存储，并已嵌入报告/缺陷单。
- [ ] 已核对关键控件、动作结果及刷新后的持久化表现；受阻项写明停在哪一步。
- [ ] 包装任务已结束，或多轮操作后已执行 `turbo-stop.js`；`node {baseDir}/bin/turbo-status.js --check` 返回 0。
- [ ] 纯数据类断言来自 `turbo-api.js` 回包或抓包而非仅凭 DOM 文本。
