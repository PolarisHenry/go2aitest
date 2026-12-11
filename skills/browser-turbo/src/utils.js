import { acquireLease, connectRaw, localEndpoint, registerTarget } from "./lifecycle.js";

export function parseArgs(argv) {
  const args = { _: [] };
  for (let i = 2; i < argv.length; i++) {
    const arg = argv[i];
    if (arg.startsWith("--")) {
      const key = arg.slice(2);
      if (i + 1 < argv.length && !argv[i + 1].startsWith("--")) {
        args[key] = argv[++i];
      } else {
        args[key] = true;
      }
    } else if (arg.startsWith("-")) {
      const key = arg.slice(1);
      if (i + 1 < argv.length && !argv[i + 1].startsWith("-")) {
        args[key] = argv[++i];
      } else {
        args[key] = true;
      }
    } else {
      args._.push(arg);
    }
  }
  return args;
}

export async function connectBrowser(timeout = 4000) {
  const release = await acquireLease();
  try {
    let browser;
    try { browser = await connectRaw(Math.min(timeout, 1500)); }
    catch (err) {
      if (!localEndpoint) throw err;
      const { spawn } = await import("node:child_process");
      const { fileURLToPath } = await import("node:url");
      console.error("ℹ 正在启动受管 Chrome（带空闲自动回收）...");
      // Wait for the launcher; do not leave an unobserved detached launcher.
      await new Promise((resolve, reject) => {
        const child = spawn(process.execPath, [fileURLToPath(new URL("../bin/turbo-start.js", import.meta.url)), "--profile"], {
          stdio: ["ignore", "ignore", "inherit"],
        });
        child.once("error", reject);
        child.once("exit", code => code === 0 ? resolve() : reject(new Error(`Chrome 启动失败 (${code})`)));
      });
      browser = await connectRaw(timeout);
    }
    const disconnect = browser.disconnect.bind(browser);
    browser.disconnect = () => {
      try { return disconnect(); } finally { release(); }
    };
    browser.once("disconnected", release);
    const newPage = browser.newPage.bind(browser);
    browser.newPage = async (...args) => {
      const page = await newPage(...args);
      registerTarget(page.target()._targetId);
      return page;
    };
    return browser;
  } catch (err) {
    release();
    throw err;
  }
}

export async function getTargetPage(browser, tabKeyword = null, targetId = null) {
  const pages = await browser.pages();
  if (!pages || pages.length === 0) {
    console.error("✗ 浏览器中未找到任何打开的标签页");
    process.exit(1);
  }

  // 1. If explicit targetId is provided, match immediately
  if (targetId) {
    const matched = pages.find((p) => p.target()._targetId === targetId);
    if (matched) return matched;
    console.error(`✗ 未找到 Target ID 为 "${targetId}" 的标签页`);
    process.exit(1);
  }

  // Filter out internal system/extension tabs unless explicitly requested
  const pageInfos = await Promise.all(
    pages.map(async (p, idx) => {
      try {
        const title = await p.title();
        const url = p.url();
        const isInternal =
          url.startsWith("chrome://") ||
          url.startsWith("about:") ||
          url.startsWith("chrome-extension://");
        const tId = p.target()._targetId;
        return { page: p, title, url, isInternal, idx, targetId: tId };
      } catch {
        return { page: p, title: "", url: "", isInternal: true, idx, targetId: "" };
      }
    })
  );

  if (tabKeyword) {
    // Also support passing targetId directly via tabKeyword
    const matchedByTargetId = pageInfos.find((info) => info.targetId === tabKeyword);
    if (matchedByTargetId) return matchedByTargetId.page;

    const kw = tabKeyword.toLowerCase();
    const matched = pageInfos.find(
      (info) =>
        info.title.toLowerCase().includes(kw) || info.url.toLowerCase().includes(kw)
    );
    if (matched) {
      return matched.page;
    }
    console.error(`✗ 未找到匹配关键词或 Target ID "${tabKeyword}" 的标签页。当前打开的标签页列表：`);
    for (const info of pageInfos) {
      console.error(`  - [${info.idx}] "${info.title}" (${info.url}) [Target: ${info.targetId}]`);
    }
    process.exit(1);
  }

  // Default: find the last non-internal business tab
  const businessTabs = pageInfos.filter((info) => !info.isInternal);
  if (businessTabs.length > 0) {
    return businessTabs[businessTabs.length - 1].page;
  }

  // Fallback to the last tab
  return pages[pages.length - 1];
}

export async function ensureInteractive(page) {
  await page.evaluate(() => {
    if (!window.__turboHelpersInstalled) {
      window.__turboHelpersInstalled = true;
      window.__turboSetValue = function (el, val) {
        if (!el) return;
        el.focus();
        // Handle React / Vue input property descriptors
        const isInput = el.tagName === "INPUT" || el.tagName === "TEXTAREA";
        if (isInput) {
          const prototype =
            el.tagName === "INPUT"
              ? window.HTMLInputElement.prototype
              : window.HTMLTextAreaElement.prototype;
          const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
          if (descriptor && descriptor.set) {
            descriptor.set.call(el, val);
          } else {
            el.value = val;
          }
        } else {
          el.value = val;
        }
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        el.dispatchEvent(new Event("blur", { bubbles: true }));
      };
    }
  });
}
