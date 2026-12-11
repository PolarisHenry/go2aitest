#!/usr/bin/env node

import { connectBrowser, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const action = args._[0] || "list";

const browser = await connectBrowser();

if (action === "open" || action === "new" || action === "create") {
  const targetUrl = args.url || args.u || args._[1];
  if (!targetUrl) {
    console.error("✗ 请提供 --url 参数");
    await browser.disconnect();
    process.exit(1);
  }

  const page = await browser.newPage();
  const urlWithProto = targetUrl.startsWith("http") ? targetUrl : `https://${targetUrl}`;

  try {
    await page.goto(urlWithProto, {
      waitUntil: "domcontentloaded",
      timeout: 30000,
    });
    // Wait brief settle
    await new Promise((r) => setTimeout(r, 600));
  } catch (err) {
    console.error(`⚠️ 页面加载超时或部分失败: ${err.message}`);
  }

  const targetId = page.target()._targetId;
  const title = await page.title().catch(() => "");
  const currentUrl = page.url();

  await browser.disconnect();

  if (args.json) {
    console.log(JSON.stringify({ ok: true, targetId, title, url: currentUrl }, null, 2));
  } else {
    console.log(`✓ 专属业务标签页已创建成功:`);
    console.log(`  Target ID: ${targetId}`);
    console.log(`  标题: ${title}`);
    console.log(`  URL: ${currentUrl}`);
    console.log(`\n💡 后续子Agent请使用: --target "${targetId}" 进行无冲突并行实测`);
  }
} else if (action === "close") {
  const targetId = args.target || args.t || args.tab || args._[1];
  if (!targetId) {
    console.error("✗ 请提供要关闭的 --target <targetId> 或 --tab <关键词>");
    await browser.disconnect();
    process.exit(1);
  }

  const pages = await browser.pages();
  const matched = pages.find((p) => {
    const tId = p.target()._targetId;
    return tId === targetId || p.url().includes(targetId);
  });

  if (!matched) {
    console.error(`✗ 未找到匹配 Target ID 或 URL "${targetId}" 的标签页`);
    await browser.disconnect();
    process.exit(1);
  }

  const closedTitle = await matched.title().catch(() => "");
  const closedTargetId = matched.target()._targetId;
  await matched.close();
  await browser.disconnect();

  if (args.json) {
    console.log(JSON.stringify({ ok: true, closedTargetId }, null, 2));
  } else {
    console.log(`✓ 标签页已安全关闭并释放内存: [${closedTargetId}] "${closedTitle}"`);
  }
} else {
  // list
  const pages = await browser.pages();
  const list = [];
  for (let i = 0; i < pages.length; i++) {
    const p = pages[i];
    const targetId = p.target()._targetId;
    const title = await p.title().catch(() => "");
    const url = p.url();
    const isInternal =
      url.startsWith("chrome://") ||
      url.startsWith("about:") ||
      url.startsWith("chrome-extension://");
    list.push({ idx: i + 1, targetId, title, url, isInternal });
  }

  await browser.disconnect();

  if (args.json) {
    console.log(JSON.stringify(list, null, 2));
  } else {
    console.log(`\n📑 当前 Chrome 打开的标签页 (${list.length}个):`);
    console.log("------------------------------------------------------------");
    for (const item of list) {
      const tag = item.isInternal ? "[系统/插件]" : "[业务]";
      console.log(`  [${item.idx}] ${tag} ${item.title || "无标题"}`);
      console.log(`      Target ID: ${item.targetId}`);
      console.log(`      URL: ${item.url}`);
    }
    console.log("------------------------------------------------------------\n");
  }
}
