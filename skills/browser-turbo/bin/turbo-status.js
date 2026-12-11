#!/usr/bin/env node
import { withLock, managedProcesses, activeLeases, idleSeconds, idleAge, runtimeDir, alive } from "../src/lifecycle.js";
import fs from "node:fs";
import path from "node:path";
await withLock(async () => {
  const processes = managedProcesses();
  const leases = activeLeases();
  let watcher;
  try { watcher = JSON.parse(fs.readFileSync(path.join(runtimeDir, "watcher.json"), "utf8")); } catch {}
  const watching = Boolean(watcher && alive(watcher.pid));
  const idle = idleAge();
  console.log(JSON.stringify({ running: processes.length > 0, processes: processes.map(p => p.pid),
    active: leases.length, sessions: leases.filter(l => l.kind === "session").length,
    idleSeconds: Number.isFinite(idle) ? Math.round(idle) : null,
    idleTimeout: idleSeconds(), watcher: watching }, null, 2));
  if (process.argv.includes("--check") && processes.length &&
    (!watching || !leases.length)) process.exitCode = 1;
});
