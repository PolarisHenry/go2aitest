#!/usr/bin/env node

import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const code = args.eval || args.e || args._.join(" ");

if (!code) {
  console.log("用法: turbo-eval.js [--tab <关键词>] 'JavaScript表达式或代码'");
  console.log("\n示例:");
  console.log("  turbo-eval.js --tab \"广告费\" 'document.title'");
  console.log("  turbo-eval.js --tab \"广告费\" 'localStorage.getItem(\"token\")'");
  process.exit(1);
}

const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

const result = await page.evaluate(async (c) => {
  const AsyncFunction = (async () => {}).constructor;
  return await new AsyncFunction(`return (${c})`)();
}, code);

await browser.disconnect();

if (typeof result === "object" && result !== null) {
  console.log(JSON.stringify(result, null, 2));
} else {
  console.log(result);
}
