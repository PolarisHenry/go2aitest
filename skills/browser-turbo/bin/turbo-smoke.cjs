#!/usr/bin/env node
/**
 * turbo-smoke.js — 并行菜单巡检（L1 挂载级验证，不等数据加载完）
 *
 * 用法:
 *   node turbo-smoke.cjs --url "http://localhost:3000" --targets targets.json \
 *        [--workers 6] [--settle 900] [--out smoke-result.json]
 *
 * targets.json: [{"title":"xx","path":"/xx"}, ...]
 * 原理: N 个 tab 并行, 直接 URL 导航(跳过点菜单), 每页等 DOM 加载+短沉降,
 *       捕获 pageerror / console.error / 路由跳转(被踢到 login 等), 不等业务数据。
 */
const fs = require("fs");
const path = require("path");

function parseArgs() {
  const a = { workers: 3, settle: 800 };
  const argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--url") a.url = argv[++i];
    else if (argv[i] === "--targets") a.targets = argv[++i];
    else if (argv[i] === "--workers") a.workers = parseInt(argv[++i]);
    else if (argv[i] === "--settle") a.settle = parseInt(argv[++i]);
    else if (argv[i] === "--out") a.out = argv[++i];
  }
  return a;
}

(async () => {
  const args = parseArgs();
  const targets = JSON.parse(fs.readFileSync(args.targets, "utf8"));
  const base = args.url.replace(/\/$/, "");
  const outPath = args.out || path.join(process.cwd(), "smoke-result.json");

  const { connectBrowser } = await import("../src/utils.js");
  const browser = await connectBrowser();

  const results = [];
  let cursor = 0;
  const t0 = Date.now();
  const flush = () => {
    try { fs.writeFileSync(outPath, JSON.stringify(results.slice().sort((a, b) => a.i - b.i), null, 1)); } catch (e) {}
  };

  async function worker(wid) {
    const page = await browser.newPage();
    // L1 巡检不需要图片/字体/媒体资源，拦掉省内存防崩溃
    await page.setRequestInterception(true).catch(() => {});
    page.on("request", (req) => {
      const rt = req.resourceType();
      if (["image", "font", "media"].includes(rt)) req.abort().catch(() => {});
      else req.continue().catch(() => {});
    });
    const state = { errors: [], consoleErrors: [] };
    page.on("pageerror", (e) => state.errors.push(String(e).slice(0, 200)));
    page.on("console", (m) => {
      if (m.type() === "error") state.consoleErrors.push(m.text().slice(0, 200));
    });
    while (true) {
      const i = cursor++;
      if (i >= targets.length) break;
      const t = targets[i];
      state.errors = []; state.consoleErrors = [];
      const rec = { i, title: t.title, path: t.path, status: "ok", finalPath: "", pageTitle: "", headText: "", errors: [], consoleErrors: [] };
      try {
        const resp = await page.goto(base + t.path, { waitUntil: "domcontentloaded", timeout: 20000 });
        await new Promise((r) => setTimeout(r, args.settle));
        const info = await page.evaluate(() => {
          const main = document.querySelector(".app-main, .el-main, main") || document.body;
          return {
            path: location.pathname,
            title: document.title,
            head: (main.innerText || "").replace(/\s+/g, " ").trim().slice(0, 70),
          };
        }).catch(() => ({ path: "?", title: "?", head: "" }));
        rec.finalPath = info.path;
        rec.pageTitle = info.title;
        rec.headText = info.head;
        const http = resp ? resp.status() : 0;
        if (http >= 400) rec.status = "http_" + http;
        if (info.path !== t.path && !(info.path === t.path + "/")) rec.status = rec.status === "ok" ? "redirect:" + info.path : rec.status;
        if (state.errors.length) rec.status = rec.status === "ok" ? "pageerror" : rec.status + "+pageerror";
        if (!info.head && rec.status === "ok") rec.status = "empty";
        rec.errors = state.errors.slice(0, 3);
        rec.consoleErrors = state.consoleErrors.slice(0, 3);
      } catch (e) {
        rec.status = "timeout_or_nav_fail";
        rec.errors = [String(e).slice(0, 150)];
      }
      results.push(rec);
      flush();
      if (results.length % 50 === 0) console.error(`  [${((Date.now() - t0) / 1000).toFixed(0)}s] ${results.length}/${targets.length}`);
    }
    await page.close().catch(() => {});
  }

  await Promise.all(Array.from({ length: args.workers }, (_, i) => worker(i)).map(p => p.catch(e => console.error("worker died:", String(e).slice(0, 100)))));
  results.sort((a, b) => a.i - b.i);
  flush();

  const bad = results.filter((r) => r.status !== "ok");
  console.log(`DONE ${results.length} pages in ${((Date.now() - t0) / 1000).toFixed(0)}s (${args.workers} workers)`);
  console.log(`OK: ${results.length - bad.length}, ABNORMAL: ${bad.length}`);
  const byStatus = {};
  bad.forEach((r) => (byStatus[r.status.split("+")[0]] = (byStatus[r.status.split("+")[0]] || 0) + 1));
  console.log("by status:", JSON.stringify(byStatus));
  console.log("report ->", outPath);
  browser.disconnect();
})().catch((e) => { console.error(e); process.exit(1); });
