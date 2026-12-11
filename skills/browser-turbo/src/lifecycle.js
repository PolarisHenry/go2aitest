import fs from "node:fs";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { execFileSync, spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

export const debugURL = process.env.CHROME_DEBUG_URL || "http://127.0.0.1:9222";
const endpoint = new URL(debugURL);
export const localEndpoint = ["localhost", "127.0.0.1", "[::1]"].includes(endpoint.hostname);
export const port = Number(endpoint.port || 80);
export const profileDir = process.env.BROWSER_TURBO_PROFILE_DIR || `${process.env.HOME}/.cache/browser-turbo`;
export const runtimeDir = process.env.BROWSER_TURBO_RUNTIME_DIR || `${profileDir}-runtime`;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const read = file => { try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch { return null; } };
export function alive(pid) {
  try { process.kill(pid, 0); return true; } catch (err) { return err.code === "EPERM"; }
}
function processStart(pid) {
  try { return execFileSync("ps", ["-p", String(pid), "-o", "lstart="], { encoding: "utf8" }).trim(); }
  catch { return null; }
}
function recordAlive(record) {
  return record && alive(record.pid) && record.start === processStart(record.pid);
}
function init() {
  fs.mkdirSync(runtimeDir, { recursive: true, mode: 0o700 });
  for (const dir of ["leases", "targets"]) fs.mkdirSync(path.join(runtimeDir, dir), { recursive: true });
}
function write(file, value) {
  const tmp = `${file}.${process.pid}.${randomUUID()}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(value), { mode: 0o600 });
  fs.renameSync(tmp, file);
}
function touch() { fs.writeFileSync(path.join(runtimeDir, "activity"), String(Date.now())); }

// All acquisitions and shutdown decisions share this lock, so a new command
// cannot be admitted halfway through an idle shutdown.
export async function withLock(fn) {
  init();
  const lock = path.join(runtimeDir, "lock");
  const deadline = Date.now() + 15000;
  while (true) {
    try {
      fs.mkdirSync(lock);
      fs.writeFileSync(path.join(lock, "pid"), String(process.pid));
      break;
    } catch (err) {
      if (err.code !== "EEXIST") throw err;
      let owner;
      try { owner = Number(fs.readFileSync(path.join(lock, "pid"), "utf8")); } catch {}
      if (owner && !alive(owner)) fs.rmSync(lock, { recursive: true, force: true });
      else if (!owner) {
        try { if (Date.now() - fs.statSync(lock).mtimeMs > 2000) fs.rmSync(lock, { recursive: true, force: true }); } catch {}
      }
      if (Date.now() > deadline) throw new Error("等待 browser-turbo 生命周期锁超时");
      await sleep(50);
    }
  }
  try { return await fn(); }
  finally { fs.rmSync(lock, { recursive: true, force: true }); }
}

export function managedProcesses() {
  if (!localEndpoint) return [];
  const rows = execFileSync("ps", ["-axo", "pid=,ppid=,command="], { encoding: "utf8" })
    .trim().split("\n").map(line => {
      const m = line.trim().match(/^(\d+)\s+(\d+)\s+(.*)$/);
      return m && { pid: Number(m[1]), ppid: Number(m[2]), command: m[3] };
    }).filter(Boolean);
  const binary = process.env.CHROME_BIN || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const prefix = binary.includes("/Contents/") ? `${binary.split("/Contents/")[0]}/Contents/` : `${binary} `;
  const owned = rows.filter(p => p.command.startsWith(prefix) &&
    (`${p.command} `).includes(`--user-data-dir=${profileDir} `));
  const ids = new Set(owned.map(p => p.pid));
  let added;
  do {
    added = false;
    for (const p of rows) if (ids.has(p.ppid) && !ids.has(p.pid)) { ids.add(p.pid); added = true; }
  } while (added);
  return rows.filter(p => ids.has(p.pid));
}
export function managedMain() {
  return managedProcesses().find(p => (`${p.command} `).includes(`--remote-debugging-port=${port} `) &&
    !p.command.includes("--type="));
}
export function activeLeases() {
  init();
  const leases = [];
  for (const name of fs.readdirSync(path.join(runtimeDir, "leases"))) {
    const file = path.join(runtimeDir, "leases", name);
    const lease = read(file);
    if (recordAlive(lease)) leases.push(lease);
    else fs.rmSync(file, { force: true });
  }
  return leases;
}
export function idleSeconds() {
  const configured = read(path.join(runtimeDir, "settings.json"))?.idleSeconds ?? 120;
  return configured;
}
export function setIdleSeconds(value) {
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds <= 0) throw new Error("idle-timeout 必须是大于 0 的秒数");
  init();
  write(path.join(runtimeDir, "settings.json"), { idleSeconds: seconds });
}
export function idleAge() {
  try { return (Date.now() - fs.statSync(path.join(runtimeDir, "activity")).mtimeMs) / 1000; }
  catch { return Infinity; }
}
export function ensureWatcher() {
  init();
  const file = path.join(runtimeDir, "watcher.json");
  const existing = read(file);
  if (recordAlive(existing)) return;
  const child = spawn(process.execPath, [fileURLToPath(new URL("../bin/turbo-watch.js", import.meta.url))], {
    detached: true, stdio: "ignore", env: process.env,
  });
  child.unref();
  write(file, { pid: child.pid, start: processStart(child.pid) });
}
export async function acquireLease(kind = "command", session = process.env.BROWSER_TURBO_SESSION) {
  if (!localEndpoint) return () => {};
  return withLock(async () => {
    const id = randomUUID();
    const file = path.join(runtimeDir, "leases", `${id}.json`);
    write(file, { id, pid: process.pid, start: processStart(process.pid), kind, session });
    touch();
    ensureWatcher();
    let released = false;
    const release = () => {
      if (released) return;
      released = true;
      try { fs.rmSync(file, { force: true }); touch(); } catch {}
      process.off("exit", release);
    };
    process.once("exit", release);
    return release;
  });
}
export function registerTarget(targetId) {
  const session = process.env.BROWSER_TURBO_SESSION;
  if (session && localEndpoint) write(path.join(runtimeDir, "targets", `${targetId}.json`), { session, targetId });
}

export async function connectRaw(timeout = 2000) {
  const controller = new AbortController();
  let expired = false;
  let timer;
  const connection = (async () => {
    const version = await fetch(new URL("/json/version", debugURL), { signal: controller.signal });
    if (!version.ok) throw new Error(`Chrome 调试端口返回 ${version.status}`);
    const { webSocketDebuggerUrl } = await version.json();
    const browser = await puppeteer.connect({ browserWSEndpoint: webSocketDebuggerUrl, defaultViewport: null, protocolTimeout: Math.max(timeout, 30000) });
    if (expired) { browser.disconnect(); throw new Error("Chrome 连接已超时"); }
    return browser;
  })();
  try {
    return await Promise.race([connection, new Promise((_, reject) => {
      timer = setTimeout(() => { expired = true; controller.abort(); reject(new Error("Chrome 连接超时")); }, timeout);
    })]);
  } finally { clearTimeout(timer); }
}
// Caller holds withLock. Only this profile's processes are eligible for signals.
export async function stopUnlocked({ force = false } = {}) {
  const leases = activeLeases();
  if (leases.length && !force) throw new Error(`还有 ${leases.length} 个任务/命令正在使用浏览器，拒绝关闭`);
  const before = managedProcesses();
  const main = managedMain();
  let graceful = false;
  if (main) {
    let browser;
    try {
      browser = await connectRaw();
      const cdp = await browser.target().createCDPSession();
      const info = await cdp.send("SystemInfo.getProcessInfo");
      if (!info.processInfo.some(p => p.type === "browser" && p.id === main.pid))
        throw new Error("调试端口与受管 Chrome PID 不一致");
      graceful = true;
      await browser.close();
    } catch { /* Verified profile PIDs below provide the fallback. */ }
    finally { browser?.disconnect(); }
  }
  let remaining = before.filter(p => alive(p.pid));
  // CDP close returns before the OS processes disappear. Give Chrome time to
  // flush cookies/profile databases before considering a termination signal.
  if (!graceful && main && alive(main.pid)) {
    try { process.kill(main.pid, "SIGTERM"); } catch {}
    graceful = true;
  }
  if (graceful) {
    for (let i = 0; i < 40 && remaining.length; i++) {
      await sleep(100);
      remaining = remaining.filter(p => alive(p.pid));
    }
  }
  if (remaining.length) {
    for (const p of remaining) { try { process.kill(p.pid, "SIGTERM"); } catch {} }
    for (let i = 0; i < 30 && remaining.length; i++) {
      await sleep(100);
      remaining = remaining.filter(p => alive(p.pid));
    }
  }
  if (remaining.length || managedProcesses().length) throw new Error("Chrome 进程尚未全部退出，未清理锁文件");
  for (const name of ["SingletonLock", "SingletonSocket", "SingletonCookie"])
    fs.rmSync(path.join(profileDir, name), { force: true });
  fs.rmSync(path.join(runtimeDir, "targets"), { recursive: true, force: true });
  fs.mkdirSync(path.join(runtimeDir, "targets"), { recursive: true });
  if (!activeLeases().length) fs.rmSync(path.join(runtimeDir, "watcher.json"), { force: true });
}
export async function finishSession(session) {
  if (!localEndpoint) return { stopped: false, active: 0 };
  return withLock(async () => {
    const busy = activeLeases();
    if (busy.some(l => l.session === session)) throw new Error("该任务仍有命令运行，暂不清理标签页");
    const targets = fs.readdirSync(path.join(runtimeDir, "targets")).map(name => ({
      file: path.join(runtimeDir, "targets", name), value: read(path.join(runtimeDir, "targets", name)),
    })).filter(t => t.value?.session === session);
    if (busy.length) {
      if (targets.length && managedMain()) {
        const browser = await connectRaw();
        try {
          for (const page of await browser.pages())
            if (targets.some(t => t.value.targetId === page.target()._targetId)) await page.close();
        } finally { browser.disconnect(); }
      }
      for (const t of targets) fs.rmSync(t.file, { force: true });
      return { stopped: false, active: busy.length };
    }
    await stopUnlocked();
    return { stopped: true, active: 0 };
  });
}
