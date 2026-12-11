#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { withLock, activeLeases, managedProcesses, idleAge, idleSeconds, stopUnlocked, runtimeDir } from "../src/lifecycle.js";

const registered = () => {
  try { return JSON.parse(fs.readFileSync(path.join(runtimeDir, "watcher.json"), "utf8")).pid === process.pid; }
  catch { return false; }
};
// Registration polling does no process scan or CDP work. It lets an explicitly
// stopped browser's watcher exit within one second, even with a long idle TTL.
const pause = async ms => {
  const end = Date.now() + ms;
  while (registered() && Date.now() < end)
    await new Promise(resolve => setTimeout(resolve, Math.min(1000, end - Date.now())));
};
try {
  while (registered()) {
    const done = await withLock(async () => {
      if (activeLeases().length) return false;
      if (managedProcesses().length) {
        if (idleAge() < idleSeconds()) return false;
        await stopUnlocked();
      }
      // Remove our registration before admitting a new command, which must
      // launch a replacement watcher rather than reuse this exiting process.
      if (registered()) fs.rmSync(path.join(runtimeDir, "watcher.json"), { force: true });
      return true;
    });
    if (done) break;
    await pause(Math.min(15000, idleSeconds() * 1000));
  }
} catch (err) {
  fs.appendFileSync(path.join(runtimeDir, "watcher-error.log"), `${new Date().toISOString()} ${err.message}\n`);
  process.exitCode = 1;
} finally {
  if (registered()) await withLock(async () => {
    const file = path.join(runtimeDir, "watcher.json");
    try {
      if (JSON.parse(fs.readFileSync(file, "utf8")).pid === process.pid) fs.rmSync(file, { force: true });
    } catch {}
  });
}
