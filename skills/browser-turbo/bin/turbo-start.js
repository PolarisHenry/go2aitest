#!/usr/bin/env node
import fs from "node:fs";
import { spawn, execFileSync } from "node:child_process";
import { parseArgs } from "../src/utils.js";
import { acquireLease, withLock, activeLeases, managedMain, managedProcesses,
  stopUnlocked, connectRaw, setIdleSeconds, profileDir, debugURL, localEndpoint, port } from "../src/lifecycle.js";

const args = parseArgs(process.argv);
if (!localEndpoint) throw new Error("turbo-start 只启动本机浏览器；远程端点请直接连接");
const headful = args.headful || args.headed || args.gui || args.visible ||
  process.env.HEADED === "true" || process.env.HEADLESS === "false";
const binary = process.env.CHROME_BIN || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const release = await acquireLease("start");
try {
  await withLock(async () => {
    if (args["idle-timeout"] !== undefined || process.env.BROWSER_TURBO_IDLE_SECONDS)
      setIdleSeconds(args["idle-timeout"] ?? process.env.BROWSER_TURBO_IDLE_SECONDS);
    const main = managedMain();
    if (main) {
      const modeChanged = main.command.includes("--headless") === Boolean(headful);
      if (modeChanged || args.restart || args.r || args.force) {
        if (activeLeases().some(l => l.pid !== process.pid))
          throw new Error("其他任务/命令正在使用实例，不能切换模式或重启");
        await stopUnlocked({ force: true }); // Our own startup lease is the only holder.
      } else {
        const browser = await connectRaw();
        browser.disconnect();
        console.log(`✓ 复用受管 Chrome (${debugURL})，空闲自动回收已启用`);
        return;
      }
    }
    // An endpoint served by a different profile must never be reused or closed.
    let occupied;
    try { occupied = await connectRaw(); } catch {}
    if (occupied) {
      occupied.disconnect();
      throw new Error(`调试端点 ${debugURL} 被其他浏览器占用，拒绝接管`);
    }
    if (managedProcesses().length) throw new Error("旧 Chrome 子进程尚未退出，请先运行 turbo-stop");
    fs.mkdirSync(profileDir, { recursive: true });
    for (const name of ["SingletonLock", "SingletonSocket", "SingletonCookie"])
      fs.rmSync(`${profileDir}/${name}`, { force: true });
    // Reuse the dedicated profile's persisted login. Copy the personal profile
    // only on first use; repeated --delete copies used to overwrite login state.
    if ((args.profile || args.p) && !fs.existsSync(`${profileDir}/Local State`)) {
      const source = `${process.env.HOME}/Library/Application Support/Google/Chrome/`;
      if (fs.existsSync(source)) execFileSync("rsync", ["-a",
        "--exclude=Singleton*", "--exclude=*/Sessions/*", "--exclude=*/Current Session",
        "--exclude=*/Current Tabs", "--exclude=*/Last Session", "--exclude=*/Last Tabs",
        source, `${profileDir}/`], { stdio: "pipe" });
    }
    // This dedicated profile keeps authentication, not previous test workloads.
    // Do this before launch: closing restored tabs afterwards is too late to
    // prevent their scripts and network requests from running.
    const stateFile = `${profileDir}/Local State`;
    const state = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile, "utf8")) : {};
    const activeProfile = state.profile?.last_used || "Default";
    if (!/^(Default|Profile [0-9]+)$/.test(activeProfile))
      throw new Error("无法安全识别 Chrome 配置目录，拒绝修改启动配置");
    const activeDir = `${profileDir}/${activeProfile}`;
    if (fs.existsSync(activeDir) && fs.lstatSync(activeDir).isSymbolicLink())
      throw new Error("Chrome 配置目录不能是符号链接");
    fs.mkdirSync(activeDir, { recursive: true });
    const preferencesFile = `${activeDir}/Preferences`;
    if (fs.existsSync(preferencesFile) && fs.lstatSync(preferencesFile).isSymbolicLink())
      throw new Error("Chrome Preferences 不能是符号链接");
    const preferences = fs.existsSync(preferencesFile)
      ? JSON.parse(fs.readFileSync(preferencesFile, "utf8")) : {};
    preferences.session = { ...preferences.session, restore_on_startup: 5, startup_urls: [] };
    preferences.profile = { ...preferences.profile, exit_type: "Normal", exited_cleanly: true };
    const temporaryPreferences = `${preferencesFile}.${process.pid}.tmp`;
    try {
      fs.writeFileSync(temporaryPreferences, JSON.stringify(preferences), { mode: 0o600 });
      fs.renameSync(temporaryPreferences, preferencesFile);
    } finally { fs.rmSync(temporaryPreferences, { force: true }); }
    const flags = [`--remote-debugging-port=${port}`, `--user-data-dir=${profileDir}`,
      `--profile-directory=${activeProfile}`,
      "--no-first-run", "--no-default-browser-check", "--disable-background-networking"];
    if (!args.extensions) flags.push("--disable-extensions");
    if (!headful) flags.push("--headless=new", "--window-size=1920,1080");
    flags.push("about:blank");
    const child = spawn(binary, flags, { detached: true, stdio: "ignore" });
    await new Promise((resolve, reject) => { child.once("spawn", resolve); child.once("error", reject); });
    child.unref();
    let connected = false;
    for (let i = 0; i < 30; i++) {
      try {
        const browser = await connectRaw(1500);
        browser.disconnect();
        connected = true;
        break;
      } catch { await new Promise(resolve => setTimeout(resolve, 400)); }
    }
    if (!connected) {
      await stopUnlocked({ force: true });
      throw new Error("无法连接到新启动的 Chrome，已清理本次启动的实例");
    }
    console.log(`✓ Chrome 启动成功 (${debugURL})，空闲自动回收已启用`);
  });
} catch (err) {
  console.error(`✗ ${err.message}`);
  process.exitCode = 1;
} finally { release(); }
