#!/usr/bin/env node

import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

const title = await page.title();
const url = page.url();

const tree = await page.evaluate((includeNav) => {
  function isVisible(el) {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    const style = window.getComputedStyle(el);
    return (
      style.display !== "none" &&
      style.visibility !== "hidden" &&
      style.opacity !== "0" &&
      r.bottom >= 0 &&
      r.right >= 0
    );
  }

  function getCleanLabel(el) {
    if (el.getAttribute("aria-label")) return el.getAttribute("aria-label").trim();
    const formItem = el.closest(".el-form-item, .ant-form-item, .form-group, label");
    if (formItem) {
      const labelEl = formItem.querySelector(
        ".el-form-item__label, .ant-form-item-label, label"
      );
      if (labelEl && labelEl !== el) {
        const txt = labelEl.textContent.trim().replace(/[*：:]/g, "");
        if (txt) return txt;
      }
    }
    const prev = el.previousElementSibling;
    if (prev && (prev.tagName === "LABEL" || prev.tagName === "SPAN")) {
      const txt = prev.textContent.trim().replace(/[*：:]/g, "");
      if (txt && txt.length < 20) return txt;
    }
    return "";
  }

  function getSelector(el) {
    if (el.id) return `#${CSS.escape(el.id)}`;
    if (el.name) return `[name="${CSS.escape(el.name)}"]`;
    if (el.getAttribute("placeholder"))
      return `[placeholder="${CSS.escape(el.getAttribute("placeholder"))}"]`;
    if (el.tagName === "BUTTON") {
      const txt = el.textContent.trim();
      if (txt && txt.length < 25) return `button:has-text("${txt}")`;
    }
    const path = [];
    let cur = el;
    while (cur && cur !== document.body && path.length < 3) {
      let segment = cur.tagName.toLowerCase();
      if (cur.className && typeof cur.className === "string") {
        const firstClass = cur.className
          .trim()
          .split(/\s+/)
          .filter((c) => !c.startsWith("is-") && !c.includes("--"))[0];
        if (firstClass) segment += `.${CSS.escape(firstClass)}`;
      }
      path.unshift(segment);
      cur = cur.parentElement;
    }
    return path.join(" > ");
  }

  function isSidebarOrNav(el) {
    return !!el.closest(
      "aside, nav, .sidebar-container, .reset-menu-style, .el-menu, .ant-layout-sider, .sidebar"
    );
  }

  // 1. Inputs
  const inputCandidates = Array.from(
    document.querySelectorAll("input, textarea, select")
  ).filter(isVisible);

  const inputs = [];
  for (const el of inputCandidates) {
    if (!includeNav && isSidebarOrNav(el)) continue;
    const type = (el.getAttribute("type") || "text").toLowerCase();
    if (type === "hidden") continue;

    inputs.push({
      role: el.tagName.toLowerCase() === "textarea" ? "textarea" : `input[${type}]`,
      label: getCleanLabel(el),
      placeholder: el.getAttribute("placeholder") || "",
      value: el.value !== undefined ? String(el.value) : "",
      disabled: el.disabled || el.classList.contains("is-disabled") || undefined,
      selector: getSelector(el),
    });
  }

  // 2. Buttons
  const buttonCandidates = Array.from(
    document.querySelectorAll(
      'button, [role="button"], .el-button, .ant-btn, input[type="submit"], input[type="button"]'
    )
  ).filter(isVisible);

  const buttons = [];
  for (const el of buttonCandidates) {
    if (!includeNav && isSidebarOrNav(el)) continue;
    const text = (el.innerText || el.textContent || "").trim().replace(/\s+/g, " ");
    if (!text || text.length > 30) continue;

    buttons.push({
      role: "button",
      text,
      disabled: el.disabled || el.classList.contains("is-disabled") || undefined,
      selector: getSelector(el),
    });
  }

  // 3. Main Links (if requested or key tabs)
  const links = [];
  if (includeNav) {
    const linkCandidates = Array.from(document.querySelectorAll("a[href]")).filter(isVisible);
    for (const el of linkCandidates.slice(0, 30)) {
      const text = el.textContent.trim().replace(/\s+/g, " ");
      if (text && text.length < 30) {
        links.push({
          role: "link",
          text,
          href: el.getAttribute("href"),
          selector: getSelector(el),
        });
      }
    }
  }

  return { inputs, buttons, links };
}, !!args.nav);

await browser.disconnect();

if (args.json) {
  console.log(JSON.stringify({ title, url, tree }, null, 2));
} else {
  console.log(`\n📌 目标页面: "${title}"`);
  console.log(`🌐 URL: ${url}\n`);

  console.log(`📝 表单与输入项 (${tree.inputs.length}个):`);
  console.log("------------------------------------------------------------");
  let idx = 1;
  for (const item of tree.inputs) {
    const parts = [`[#${idx++}]`, `<${item.role}>`];
    if (item.label) parts.push(`【${item.label}】`);
    if (item.placeholder) parts.push(`占位:"${item.placeholder}"`);
    if (item.value) parts.push(`值:"${item.value}"`);
    if (item.disabled) parts.push(`[禁用]`);
    parts.push(`-> \`${item.selector}\``);
    console.log(parts.join(" "));
  }

  console.log(`\n⚡ 操作按钮 (${tree.buttons.length}个):`);
  console.log("------------------------------------------------------------");
  for (const item of tree.buttons) {
    const parts = [`[#${idx++}]`, `【${item.text}】`];
    if (item.disabled) parts.push(`[禁用]`);
    parts.push(`-> \`${item.selector}\``);
    console.log(parts.join(" "));
  }

  if (args.nav && tree.links.length > 0) {
    console.log(`\n🔗 导航链接 (${tree.links.length}个):`);
    console.log("------------------------------------------------------------");
    for (const item of tree.links) {
      console.log(`[#${idx++}] "${item.text}" (${item.href}) -> \`${item.selector}\``);
    }
  }
  console.log("\n💡 提示: 可通过 `turbo-act.js --actions '[{\"fill\": \"#id\", \"val\": \"...\"}, {\"click\": \"button\"}]'` 一键执行。\n");
}
