#!/usr/bin/env node

import path from "node:path";
import fs from "node:fs";
import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

const defaultDir =
  process.env.SCRATCH_DIR ||
  path.join(process.cwd(), ".tmp");
fs.mkdirSync(defaultDir, { recursive: true });

const filename = args.name
  ? `${args.name}.png`
  : `shot_${Date.now()}.png`;
const outputPath = args.output || args.o || path.join(defaultDir, filename);

const highlightTarget = args.highlight || args.h || null;
// 旁注文字：人话标签（如「商品列表为空」）。缺省时不画任何徽标，只画红框——
// 严禁把 CSS 选择器字符串画到图上去（L-071：截图出现 [data-qa=xx] 被用户退回）。
const highlightLabel = args.label || args.l || "";
// 多区域标注：--marks '[{"selector":"...","label":"..."}, ...]'
// 每个区域独立红框 + 白底红字圆角旁注，自动 ①②③ 编号（优雅易懂优先，L-075）
let marks = null;
if (args.marks) {
  try {
    marks = typeof args.marks === "string" ? JSON.parse(args.marks) : args.marks;
    if (!Array.isArray(marks) || marks.length === 0) marks = null;
  } catch (e) {
    console.error(`✗ --marks 不是合法 JSON: ${e.message}`);
    process.exit(1);
  }
} else if (highlightTarget) {
  marks = [{ selector: highlightTarget, label: highlightLabel }];
}

// 1. 画标注（红框 + 白底红字旁注，多区域自动编号）
let highlightCount = 0;
if (marks) {
  highlightCount = await page.evaluate((markList) => {
    const CIRCLE = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨"];
    const findElements = (selector) => {
      // 文本选择器：button:has-text("搜索")
      const match = selector.match(/^(.*?):has-text\((["'])(.*?)\2\)$/);
      if (match) {
        const tag = match[1].trim() || "*";
        const expectedText = match[3].trim();
        let candidates = [];
        try { candidates = Array.from(document.querySelectorAll(tag)); } catch { candidates = Array.from(document.querySelectorAll("*")); }
        return candidates.filter((el) => {
          const txt = (el.innerText || el.textContent || "").trim();
          return txt === expectedText || txt.includes(expectedText);
        });
      }
      try {
        const list = Array.from(document.querySelectorAll(selector));
        if (list.length > 0) return list;
      } catch {}
      return Array.from(document.querySelectorAll("button, a, label, input, .el-button, .el-radio, .el-tabs__item"))
        .filter((el) => (el.innerText || el.textContent || "").trim().includes(selector));
    };

    document.querySelectorAll(".__turbo_highlight_marker").forEach((e) => e.remove());

    const multi = markList.length > 1;
    let total = 0;

    markList.forEach((mark, idx) => {
      const els = findElements(mark.selector);
      if (!els || els.length === 0) return;
      total += els.length;

      els.forEach((el, i) => {
        const rect = el.getBoundingClientRect();
        const marker = document.createElement("div");
        marker.className = "__turbo_highlight_marker";
        marker.style.position = "absolute";
        marker.style.left = `${rect.left + window.scrollX - 2}px`;
        marker.style.top = `${rect.top + window.scrollY - 2}px`;
        marker.style.width = `${rect.width + 4}px`;
        marker.style.height = `${rect.height + 4}px`;
        // 细红框、圆角、无发光无填充：干净不抢内容（docs/zh/quality-spec.md §8.4）
        marker.style.border = "2px solid #d81e1e";
        marker.style.borderRadius = "4px";
        marker.style.boxShadow = "0 0 0 1px rgba(216,30,30,.18)";
        marker.style.backgroundColor = "transparent";
        marker.style.pointerEvents = "none";
        marker.style.zIndex = "2147483647";

        if (mark.label && i === 0) {
          const badge = document.createElement("div");
          const num = multi ? CIRCLE[idx] || `${idx + 1}.` : "";
          badge.textContent = num ? `${num} ${mark.label}` : mark.label;
          badge.style.position = "absolute";
          badge.style.left = "-2px";
          badge.style.whiteSpace = "nowrap";
          // 纯红字旁注：不加底色/边框/描边框，只用淡白描边光晕保证在深底上可读（L-075）
          badge.style.background = "transparent";
          badge.style.color = "#d81e1e";
          badge.style.border = "none";
          badge.style.borderRadius = "0";
          badge.style.padding = "0 2px";
          badge.style.font = "600 14px/20px -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif";
          badge.style.textShadow = "0 0 3px #fff, 0 0 3px #fff, 0 1px 2px #fff";
          // 上方空间不足则贴框内侧，避免被视口裁掉
          if (rect.top - 26 < 4) {
            badge.style.top = "3px";
          } else {
            badge.style.bottom = "100%";
            badge.style.marginBottom = "4px";
          }
          marker.appendChild(badge);
        }

        document.body.appendChild(marker);
      });
    });

    return total;
  }, marks);
}

// 2. Take the screenshot
await page.screenshot({
  path: outputPath,
  fullPage: !!args.full,
});

// 3. Cleanup markers
if (marks) {
  await page.evaluate(() => {
    document.querySelectorAll(".__turbo_highlight_marker").forEach((e) => e.remove());
  });
}

const title = await page.title();
await browser.disconnect();

console.log("\n📸 截图保存成功:");
console.log(`  - 目标页面: "${title}"`);
if (marks) {
  console.log(`  - 标注区域: ${marks.length} 个 (共标记 ${highlightCount} 处元素)`);
  marks.forEach((m, i) => console.log(`      ${marks.length > 1 ? ["①","②","③","④","⑤"][i] || i + 1 + "." : "-"} ${m.label || "(无旁注)"}  <- ${m.selector}`));
}
console.log(`  - 文件路径: ${outputPath}\n`);
