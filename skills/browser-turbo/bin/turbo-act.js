#!/usr/bin/env node

import { connectBrowser, getTargetPage, parseArgs, ensureInteractive } from "../src/utils.js";

const args = parseArgs(process.argv);
const actionsStr = args.actions || args.a || args._[0];

if (!actionsStr) {
  console.log("用法: turbo-act.js [--tab <关键词>] --actions '<JSON数组>'");
  console.log("\n示例:");
  console.log('  turbo-act.js --tab "广告费" --actions \'[');
  console.log('    {"fill": "[placeholder=\\"归属年月\\"]", "val": "2026-09"},');
  console.log('    {"click": "button:has-text(\\"搜索\\")"},');
  console.log('    {"wait": 800}');
  console.log("  ]'");
  process.exit(1);
}

let actions = [];
try {
  actions = JSON.parse(actionsStr);
  if (!Array.isArray(actions)) actions = [actions];
  if (!actions.length || actions.some(act => !act || typeof act !== "object" || Array.isArray(act))) {
    throw new Error("请提供至少一个动作对象");
  }
} catch (err) {
  console.error("✗ 解析 actions JSON 失败:", err.message);
  process.exit(1);
}

const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

// Setup action-driven network sniffing if requested
const sniffParam = args.sniffUrl || args["sniff-url"] || (args.sniff ? true : null);
const capturedResponses = [];
const pendingResponses = [];

if (sniffParam) {
  page.on("response", (resp) => {
    const u = resp.url();
    const shouldCapture =
      sniffParam === true
        ? (u.includes("/api/") || u.includes("/ares/") || u.includes("/list/") || (resp.headers()["content-type"] || "").includes("application/json"))
        : u.includes(sniffParam);

    if (shouldCapture && resp.status() < 400) {
      const task = (async () => {
        try {
          const ct = resp.headers()["content-type"] || "";
          if (ct.includes("json") || ct.includes("text") || ct.includes("plain")) {
            const text = await resp.text().catch(() => null);
            if (text) {
              let json = null;
              try { json = JSON.parse(text); } catch {}
              capturedResponses.push({
                url: u,
                status: resp.status(),
                data: json || text,
              });
            }
          }
        } catch {}
      })();
      pendingResponses.push(task);
    }
  });
}

function findElement(target) {
  if (!target) return null;

  // 1. Text selector syntax: button:has-text("搜索") or .tab-radio-group label:has-text("普通产品") or :has-text("搜索")
  const hasTextMatch = target.match(/^(.*?):has-text\((["'])(.*?)\2\)$/);
  if (hasTextMatch) {
    const tag = hasTextMatch[1].trim() || "*";
    const expectedText = hasTextMatch[3].trim();
    let candidates = [];
    try {
      candidates = Array.from(document.querySelectorAll(tag));
    } catch {
      return null;
    }

    const matches = [];
    for (const el of candidates) {
      const txt = (el.innerText || el.textContent || "").trim();
      if (txt === expectedText || txt.includes(expectedText)) {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          matches.push({ el, isExact: txt === expectedText, len: txt.length });
        }
      }
    }

    if (matches.length > 0) {
      matches.sort((a, b) => {
        if (a.isExact !== b.isExact) return a.isExact ? -1 : 1;
        return a.len - b.len;
      });
      return matches[0].el;
    }
  }

  // 2. Standard CSS selector
  try {
    const el = document.querySelector(target);
    if (el) return el;
  } catch {}

  // 3. Fallback: match by innerText if target is pure plain text
  const clickables = Array.from(
    document.querySelectorAll(
      "button, [role='button'], a, .el-button, label, .el-radio, .el-tabs__item, .el-select-dropdown__item, .el-pager li"
    )
  );
  for (const b of clickables) {
    if ((b.innerText || b.textContent || "").trim() === target.trim()) return b;
  }

  return null;
}

// Resolve selectors in the current document for every step, including after navigation.
async function runAction(act) {
  let type = act.action || act.type;
  let target = act.target || act.selector;
  const value = act.val !== undefined ? act.val : act.value;
  let waitMs = act.ms || act.timeout;
  for (const name of ["fill", "click", "select", "wait"]) {
    if (act[name] !== undefined) {
      type = name;
      if (name === "wait") waitMs = act.wait;
      else target = act[name];
      break;
    }
  }

  const log = { action: type, target };
  try {
    if (type === "wait") {
      const ms = parseInt(waitMs, 10) || 500;
      await new Promise(resolve => setTimeout(resolve, ms));
      return { ...log, status: "ok", detail: `${ms}ms` };
    }

    const handle = await page.evaluateHandle(findElement, target);
    try {
      const el = handle.asElement();
      if (!el) throw new Error(`未找到目标元素: "${target}"`);
      await el.evaluate(node => node.scrollIntoView({ behavior: "instant", block: "center", inline: "center" }));
      if (type === "click") {
        const point = await el.clickablePoint();
        await page.mouse.move(point.x, point.y);
        await el.evaluate((node, { x, y }) => {
          if (node.closest(":disabled, [aria-disabled='true']")) throw new Error("目标控件已禁用");
          const hit = document.elementFromPoint(x, y);
          if (!node.isConnected || !node.contains(hit)) throw new Error("目标点击位置被遮挡或不可见");
        }, point);
        await page.mouse.down();
        await page.mouse.up();
      } else if (type === "fill") {
        await ensureInteractive(page);
        await el.evaluate((node, val) => window.__turboSetValue(node, val), String(value ?? ""));
        log.value = String(value);
      } else if (type === "select") {
        await el.evaluate((node, val) => {
          node.value = val;
          node.dispatchEvent(new Event("change", { bubbles: true }));
        }, String(value));
        log.value = String(value);
      } else {
        throw new Error(`未知动作类型: "${type}"`);
      }
    } finally {
      await handle.dispose();
    }
    await new Promise(resolve => setTimeout(resolve, 100));
    return { ...log, status: "ok" };
  } catch (err) {
    return { ...log, status: "failed", error: err.message };
  }
}

const results = [];
for (const [index, action] of actions.entries()) {
  const result = await runAction(action);
  results.push({ step: index + 1, ...result });
  if (result.status !== "ok") break;
}
const allOk = results.every(result => result.status === "ok");
process.exitCode = allOk ? 0 : 1;

if (sniffParam) {
  // Allow pending network requests triggered by actions to settle
  await new Promise((r) => setTimeout(r, 800));
  await Promise.allSettled(pendingResponses);
}

await browser.disconnect();

const sniffOut = args.sniffOut || args["sniff-out"];
if (sniffOut && capturedResponses.length > 0) {
  try {
    const fs = await import("node:fs");
    fs.writeFileSync(sniffOut, JSON.stringify(capturedResponses, null, 2), "utf8");
    console.log(`💾 网络抓包数据已成功写入: ${sniffOut}`);
  } catch (err) {
    console.error(`⚠️ 写入抓包文件失败: ${err.message}`);
  }
}

if (args.json) {
  console.log(JSON.stringify({ logs: results, captured: capturedResponses }, null, 2));
} else {

  console.log("\n⚡ 批量动作执行结果:");
  console.log("------------------------------------------------------------");
  for (const r of results) {
    if (r.status === "ok") {
      if (r.action === "wait") {
        console.log(`[步骤 ${r.step}] ⏳ 等待 ${r.detail}`);
      } else if (r.action === "fill") {
        console.log(`[步骤 ${r.step}] ✍️ 填充 "${r.target}" => "${r.value}" (Vue/React事件已触发)`);
      } else if (r.action === "click") {
        console.log(`[步骤 ${r.step}] 👆 点击 "${r.target}"`);
      } else {
        console.log(`[步骤 ${r.step}] ✓ ${r.action} "${r.target || ""}"`);
      }
    } else {
      console.error(`[步骤 ${r.step}] ✗ ${r.action} 失败: ${r.error}`);
    }
  }
  console.log("------------------------------------------------------------");
  if (allOk) {
    console.log("✓ 全部动作流水线极速完成！\n");
  } else {
    console.log("⚠️ 动作失败，后续步骤已停止。\n");
  }

  if (capturedResponses.length > 0) {
    console.log(`📡 动作触发网络回包捕获 (${capturedResponses.length}个):`);
    console.log("------------------------------------------------------------");
    for (const item of capturedResponses) {
      console.log(`  ➔ [HTTP ${item.status}] ${item.url}`);
      const dataStr = typeof item.data === "object" ? JSON.stringify(item.data) : String(item.data);
      const preview = dataStr.length > 300 ? dataStr.slice(0, 300) + "..." : dataStr;
      console.log(`     数据: ${preview}`);
    }
    console.log("------------------------------------------------------------\n");
  }
}
