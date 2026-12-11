#!/usr/bin/env node
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { acquireLease, finishSession } from "../src/lifecycle.js";

const argv = process.argv.slice(2);
if (argv[0] === "--") argv.shift();
if (!argv.length) {
  console.error("用法: node turbo-run.js -- <命令> [参数...]；整段任务结束后自动清理浏览器");
  process.exit(1);
}
const session = randomUUID();
const release = await acquireLease("session", session);
let child;
let signal;
let escalation;
const forward = name => {
  signal = name;
  if (child?.pid) {
    try { process.kill(-child.pid, name); } catch {}
    escalation = setTimeout(() => { try { process.kill(-child.pid, "SIGKILL"); } catch {} }, 3000);
  }
};
process.on("SIGINT", () => forward("SIGINT"));
process.on("SIGTERM", () => forward("SIGTERM"));
try {
  child = spawn(argv[0], argv.slice(1), {
    stdio: "inherit", detached: true,
    env: { ...process.env, BROWSER_TURBO_SESSION: session },
  });
  process.exitCode = await new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", code => resolve(code ?? (signal === "SIGINT" ? 130 : 143)));
  });
} catch (err) {
  console.error(`✗ 任务执行失败: ${err.message}`);
  process.exitCode = 1;
} finally {
  if (escalation) clearTimeout(escalation);
  release();
  try {
    const result = await finishSession(session);
    console.error(result.stopped ? "✓ 任务结束，浏览器已关闭并验证退出" : `✓ 本任务标签页已释放，另有 ${result.active} 个占用，保留实例`);
  } catch (err) {
    console.error(`✗ 收尾失败，空闲回收将兜底: ${err.message}`);
    if (!process.exitCode) process.exitCode = 1;
  }
}
