#!/usr/bin/env node
import { parseArgs } from "../src/utils.js";
import { withLock, stopUnlocked, localEndpoint } from "../src/lifecycle.js";
const args = parseArgs(process.argv);
try {
  if (!localEndpoint) throw new Error("拒绝关闭远程浏览器");
  await withLock(() => stopUnlocked({ force: Boolean(args.force) }));
  console.log("✓ 受管 Chrome 已关闭，进程退出已验证；配置和登录态已保留");
} catch (err) {
  console.error(`✗ ${err.message}`);
  process.exitCode = 1;
}
