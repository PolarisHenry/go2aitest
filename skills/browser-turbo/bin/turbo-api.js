#!/usr/bin/env node

import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const url = args.url || args.u || args._[0];

if (!url) {
  console.log("用法: turbo-api.js [--tab <关键词>] --url <接口路径> [--method GET|POST] [--body '<JSON>']");
  console.log("\n说明:");
  console.log("  在页面安全上下文内直接发起 fetch 请求，自动携带当前登录身份（Cookie/Token/Headers），跳过UI渲染。");
  console.log("\n示例:");
  console.log('  turbo-api.js --tab "广告费" --url "/financial/api/get-ad-summary"');
  process.exit(1);
}

const method = (args.method || args.m || "GET").toUpperCase();
let bodyData = args.body || args.b || null;

const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);

const result = await page.evaluate(
  async (requestUrl, requestMethod, rawBody) => {
    try {
      const headers = {
        "Accept": "application/json, text/plain, */*",
      };

      // Try auto-detect Authorization / Admin-Token in localStorage/sessionStorage
      const token =
        localStorage.getItem("Admin-Token") ||
        localStorage.getItem("token") ||
        localStorage.getItem("admin_token") ||
        localStorage.getItem("Access-Token") ||
        sessionStorage.getItem("token");
      const sessionId =
        localStorage.getItem("session_id") ||
        sessionStorage.getItem("session_id");

      if (token) {
        headers["token"] = token;
        headers["Admin-Token"] = token;
        headers["Authorization"] = token.startsWith("Bearer ") ? token : `Bearer ${token}`;
      }
      if (sessionId) {
        headers["session_id"] = sessionId;
      }

      const options = {
        method: requestMethod,
        headers,
      };

      if (rawBody && requestMethod !== "GET") {
        headers["Content-Type"] = "application/json";
        options.body = typeof rawBody === "string" ? rawBody : JSON.stringify(rawBody);
      }

      const response = await window.fetch(requestUrl, options);
      const text = await response.text();

      let json = null;
      try {
        json = JSON.parse(text);
      } catch {}

      return {
        status: response.status,
        statusText: response.statusText,
        data: json || text,
      };
    } catch (err) {
      return {
        error: err.message,
      };
    }
  },
  url,
  method,
  bodyData
);

await browser.disconnect();

if (result.error) {
  console.error(`✗ 请求失败: ${result.error}`);
  process.exit(1);
}

console.log(`[HTTP ${result.status} ${result.statusText}]`);
if (typeof result.data === "object" && result.data !== null) {
  console.log(JSON.stringify(result.data, null, 2));
} else {
  console.log(result.data);
}
