#!/usr/bin/env node
/**
 * turbo-mock —— 页面接口拦截与响应改写（前端边界实测专用）
 *
 * 为什么要有它：很多前端校验/显隐/边界分支，靠现有测试数据永远凑不出触发条件
 * （典型：>200 单拦截、空列表、异常状态、字段缺失）。过去遇到这种情况只能退回
 * 「代码走读」，证据等级被迫降级。本工具借用 turbo 的拦截能力，把真实接口回包
 * 在**浏览器侧**改写掉，既能触发前端分支，又不动测试库任何数据。
 *
 * 用法（前台运行，占住拦截；另开一个终端跑 turbo-act / turbo-eval 触发页面行为）：
 *   node skills/browser-turbo/bin/turbo-mock.js --tab "多平台订单列表" \
 *     --url-kw "/unified/order/list/" --pad list 205 --duration 120
 *
 * 支持的改写：
 *   --url-kw <kw>        命中 URL 子串（必填，支持正则：--regex）
 *   --method <M>         只看某方法（GET/POST，默认不限）
 *   --pad <path> <N>     把该路径下的数组补到 N 条（复制现有行，并重生成 id/uuid/system_order_number）
 *   --empty <path>       把该路径下的数组清空（测空集分支）
 *   --drop <path>        删除某字段（测字段缺失）
 *   --set <path=value>   改写标量，value 会尝试 JSON 解析；支持 list[0].status 这种下标
 *   --status <code>      强制 HTTP 状态码
 *   --times <n>          只改写前 n 次命中（默认全部）
 *   --duration <sec>     保持拦截的秒数（默认 120）
 *   --verbose            每次改写打印一行摘要
 *
 * 退出：Ctrl+C 或到点自动结束，都会先关掉拦截（避免后续请求被挂住）。
 */
import { connectBrowser, getTargetPage, parseArgs } from "../src/utils.js";

const args = parseArgs(process.argv);
const urlKw = args["url-kw"];
if (!urlKw) {
  console.log("用法: turbo-mock.js --tab <关键词> --url-kw <URL子串> [改写参数] [--duration 120]");
  console.log("示例: turbo-mock.js --tab \"订单列表\" --url-kw /unified/order/list/ --pad list 205");
  console.log("      turbo-mock.js --tab \"订单列表\" --url-kw /unified/order/list/ --empty list");
  console.log("      turbo-mock.js --tab \"订单列表\" --url-kw /unified/order/list/ --set status_code=3");
  process.exit(1);
}
const urlRe = args.regex ? new RegExp(urlKw) : null;
const match = (u) => (urlRe ? urlRe.test(u) : String(u).includes(urlKw));
const method = args.method ? String(args.method).toUpperCase() : null;
const times = args.times ? parseInt(args.times, 10) : Infinity;
const duration = (args.duration ? parseInt(args.duration, 10) : 120) * 1000;
const verbose = !!args.verbose;

// 支持 a.b[0].c 的取值/赋值
function getPath(obj, path) {
  return path.split(".").reduce((o, k) => {
    if (o === undefined || o === null) return undefined;
    const m = k.match(/^([^\[]*)\[(\d+)\]$/);
    if (m) {
      const arr = m[1] ? o[m[1]] : o;
      return arr ? arr[Number(m[2])] : undefined;
    }
    return o[k];
  }, obj);
}
function setPath(obj, path, value) {
  const parts = path.split(".");
  let cur = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    const m = parts[i].match(/^([^\[]*)\[(\d+)\]$/);
    if (m) { const arr = m[1] ? cur[m[1]] : cur; cur = arr ? arr[Number(m[2])] : undefined; }
    else cur = cur[parts[i]];
    if (cur === undefined || cur === null) return false;
  }
  const last = parts[parts.length - 1];
  const m = last.match(/^([^\[]*)\[(\d+)\]$/);
  if (m) { const arr = m[1] ? cur[m[1]] : cur; if (!arr) return false; arr[Number(m[2])] = value; }
  else cur[last] = value;
  return true;
}
function parseVal(v) {
  if (/^-?\d+$/.test(v)) return Number(v);
  if (v === "true") return true;
  if (v === "false") return false;
  if (v === "null") return null;
  try { return JSON.parse(v); } catch { return v; }
}

// --pad <path> <N>：复制行并把唯一键重生成，避免前端 row-key 冲突
function padArray(j, path, n) {
  const arr = getPath(j, path);
  if (!Array.isArray(arr) || arr.length === 0) return `跳过(${path} 非数组或为空)`;
  const base = arr.length;
  for (let i = base; i < n; i++) {
    const c = JSON.parse(JSON.stringify(arr[i % base]));
    for (const k of ["id", "order_id"]) {
      if (c[k] !== undefined && c[k] !== null && /^\d+$/.test(String(c[k]))) {
        c[k] = String(BigInt(c[k]) + BigInt(i + 1));
      }
    }
    if (c.uuid !== undefined) c.uuid = `MOCK-${i}`;
    if (c.system_order_number !== undefined) c.system_order_number = `MOCK-${i}`;
    arr.push(c);
  }
  // 常见分页字段同步，避免「条数显示 20 实际 205」的错位
  for (const k of ["total_cnt", "total", "count"]) {
    if (j[k] !== undefined && typeof j[k] !== "number" && typeof j[k] !== "string") continue;
    if (j[k] !== undefined) j[k] = String(arr.length);
  }
  return `pad ${path} → ${arr.length} 条`;
}

const browser = await connectBrowser();
const targetId = args.target || args["target-id"] || null;
const page = await getTargetPage(browser, args.tab, targetId);
const pageOrigin = new URL(page.url()).origin;

let hits = 0;
let closed = false;
const summary = [];

async function handler(req) {
  const u = req.url();
  if (hits >= times || !match(u) || (method && req.method() !== method)) return req.continue();
  hits++;
  try {
    const real = await fetch(u, {
      method: req.method(),
      headers: req.headers(),
      body: ["GET", "HEAD"].includes(req.method()) ? undefined : req.postData(),
    });
    let body = await real.text();
    const actions = [];
    try {
      const j = JSON.parse(body);
      if (args.pad) {
        // 兼容两种写法：--pad "list,205" 与 --pad list 205（后者 205 会落在位置参数里）
        let [p, n] = String(args.pad).split(/[,\s]+/);
        if (n === undefined) {
          const pos = [].concat(args._ || []).filter((x) => /^\d+$/.test(String(x)));
          if (pos.length) n = pos[pos.length - 1];
        }
        actions.push(padArray(j, p, parseInt(n, 10)));
      }
      if (args.empty) {
        const p = String(args.empty);
        const arr = getPath(j, p);
        if (Array.isArray(arr)) { arr.length = 0; actions.push(`empty ${p}`); } else actions.push(`跳过(empty ${p} 非数组)`);
      }
      if (args.drop) {
        const p = String(args.drop);
        if (setPath(j, p, undefined)) actions.push(`drop ${p}`); else actions.push(`跳过(drop ${p} 不存在)`);
      }
      for (const kv of [].concat(args.set || [])) {
        const i = String(kv).indexOf("=");
        const p = String(kv).slice(0, i);
        const v = parseVal(String(kv).slice(i + 1));
        actions.push(setPath(j, p, v) ? `set ${p}=${JSON.stringify(v)}` : `跳过(set ${p} 路径不存在)`);
      }
      body = JSON.stringify(j);
    } catch (e) {
      actions.push(`非 JSON，原样返回（${String(e).slice(0, 40)}）`);
    }
    const headers = {};
    real.headers.forEach((v, k) => { headers[k] = v; });
    headers["access-control-allow-origin"] = pageOrigin;   // 保住 CORS，否则浏览器侧直接报 Failed to fetch
    headers["access-control-allow-credentials"] = "true";
    headers["content-type"] = headers["content-type"] || "application/json";
    const line = `#${hits} ${req.method()} ${u.slice(-60)} → ${[].concat(actions).join(" | ")}`;
    summary.push(line);
    if (verbose) console.log("  " + line);
    return req.respond({ status: args.status ? parseInt(args.status, 10) : real.status, headers, body });
  } catch (e) {
    if (verbose) console.log(`  #${hits} 改写失败，放行原请求：${String(e).slice(0, 60)}`);
    return req.continue();
  }
}

await page.setRequestInterception(true);
page.on("request", handler);
console.log(`[turbo-mock] 已开启拦截：${method ? method + " " : ""}*${urlKw}* → ${[].concat(args.pad ? `pad ${args.pad}` : [], args.empty ? `empty ${args.empty}` : [], args.drop ? `drop ${args.drop}` : [], args.set ? [].concat(args.set) : []).join(" | ") || "仅记录"}`);
console.log(`[turbo-mock] 保持 ${duration / 1000}s；另开终端触发页面动作（turbo-act / turbo-eval）`);

async function shutdown(reason) {
  if (closed) return;
  closed = true;
  try { await page.setRequestInterception(false); } catch {}
  console.log(`[turbo-mock] 关闭拦截（${reason}），本次命中 ${hits} 次`);
  summary.slice(0, 10).forEach((l) => console.log("  " + l));
  try { browser.disconnect(); } catch {}
  process.exit(0);
}
process.on("SIGINT", () => shutdown("Ctrl+C"));
process.on("SIGTERM", () => shutdown("SIGTERM"));
setTimeout(() => shutdown("到点"), duration);
