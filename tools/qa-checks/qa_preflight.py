#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QA 阶段门禁引擎（单一入口）

用法：
  # ① 开测前自检（版本对齐 / 数据体检提醒 / 条款覆盖）
  python3 tools/qa-checks/qa_preflight.py --stage preflight [--fetch]

  # ② 阶段清单检查（design / review / whitebox）
  python3 tools/qa-checks/qa_preflight.py --stage design --workflow-manifest tests/workflows/<需求名>/workflow.json

  # ③ 交付前自检（阶段证据 + 浏览器生命周期 + 报告 lint + 缺陷草稿 + OPML）
  python3 tools/qa-checks/qa_preflight.py --stage deliver \
      --workflow-manifest "tests/workflows/xxx/workflow.json" \
      --report-file "deliverables/reports/xxx-测试报告.md" \
      --opml "deliverables/test_case/xxx-测试用例.opml"

退出码：0 = 通过（可能含 WARN）；1 = 存在 ERROR 或未完成阻断。
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPOS = ROOT / "repos"


def _discover_git_repos():
    """发现 repos/ 下一层或两层目录中的 Git 仓库（避免嵌套重复）。"""
    if not REPOS.exists():
        return []
    found = {}
    for git_dir in sorted(REPOS.glob("*/.git")):
        found[git_dir.parent.resolve()] = git_dir.parent
    for git_dir in sorted(REPOS.glob("*/*/.git")):
        repo = git_dir.parent
        if repo.parent.resolve() not in found:
            found[repo.resolve()] = repo
    return sorted(found.values(), key=lambda p: p.as_posix())


def repo_versions(fetch: bool):
    rows = []
    for repo in _discover_git_repos():
        if fetch:
            subprocess.run(["git", "-C", str(repo), "fetch", "--quiet"], capture_output=True)

        def run(*a):
            return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True).stdout.strip()

        br = run("rev-parse", "--abbrev-ref", "HEAD")
        head = run("rev-parse", "--short", "HEAD")
        origin = run("rev-parse", "--short", f"origin/{br}") if br and br != "HEAD" else ""
        rows.append({
            "repo": repo.relative_to(REPOS).as_posix(),
            "branch": br or "-",
            "head": head or "-",
            "origin": origin,
            "aligned": (origin == head) if origin else None,
        })
    return rows


def cmd_preflight(fetch: bool):
    print("== 开测前自检 ==")
    rows = repo_versions(fetch)
    bad = [r for r in rows if r["aligned"] is False]
    print("   ① 版本对齐（分支 / HEAD / 远端是否一致）")
    if not rows:
        print("      (未在 repos/ 下检测到被测 Git 仓库；若待测源码在其他目录，请在 workflow.json 中登记真实基线)")
    for r in rows:
        flag = "✓" if r["aligned"] else ("≠ 需同步" if r["aligned"] is False else "?")
        print(f"      {flag} {r['repo']:<28} {r['branch']:<26} {r['head']} (origin {r['origin'] or '-'})")
    if bad:
        print(f"      ! 有 {len(bad)} 个仓库本地与远端不一致 → 仅对本需求涉及仓库要求对齐，其余不阻塞开测")
    print("   ② 基础环境与数据体检 → 开测前核对测试环境配置、基础数据及依赖开关，区分配置缺口与功能缺陷")
    print("   ③ 独立期望与条款矩阵 → 每条适用需求条款必须映射至可判定用例后方可进入执行", flush=True)
    return 0


def _run_browser_lifecycle_check():
    """仅检查，不拉起或关闭浏览器；其他活跃任务可继续占用。"""
    skill = ROOT / "skills/browser-turbo"
    if not (skill / "node_modules/puppeteer-core").exists():
        print("   ! WARN browser-turbo 依赖未安装，跳过浏览器进程检查")
        return 0
    try:
        result = subprocess.run(
            ["node", str(skill / "bin/turbo-status.js"), "--check"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"   ✗ 浏览器收尾检查未完成：{exc}")
        return 1
    print(result.stdout.strip() or result.stderr.strip())
    if result.returncode:
        print("   ✗ 检出无任务占用的残留实例或缺少回收进程；执行 turbo-stop.js 后重查")
    return int(result.returncode != 0)


def _run_workflow_check(manifest, stage):
    """本地阶段证据检查；缺清单或未完成时在任何外部检查前停止。"""
    if not manifest:
        print("   ✗ 缺 --workflow-manifest；先按 skills/qa-workflow/SKILL.md 登记本轮范围和证据")
        return 1
    try:
        result = subprocess.run([
            sys.executable, str(ROOT / "tools/qa-checks/workflow_check.py"),
            "--manifest", str(manifest), "--stage", stage, "--require-complete", "--require-design-quality", "--require-system-context",
        ], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"   ✗ 阶段检查未完成：{exc}")
        return 1
    return int(result.returncode != 0)


def cmd_deliver(report_files, opml, workflow_manifest=None, defect_files=None):
    print("== 交付前自检 ==")
    if _run_workflow_check(workflow_manifest, "deliver"):
        return 1
    print("   浏览器收尾检查：", flush=True)
    rc = _run_browser_lifecycle_check()

    for rf in report_files:
        print(f"   报告 lint：{rf}", flush=True)
        p = subprocess.run([sys.executable, str(ROOT / "tools/qa-checks/report_lint.py"), rf])
        rc = rc or p.returncode

    for df in (defect_files or []):
        print(f"   缺陷草稿检查：{df}", flush=True)
        p_def = subprocess.run([sys.executable, str(ROOT / "tools/qa-checks/defect_lint.py"), "validate-draft", "--desc-file", df])
        rc = rc or p_def.returncode

    if opml:
        print(f"\n   用例结构：{opml}", flush=True)
        subprocess.run([sys.executable, str(ROOT / "tools/qa-checks/opml_to_outline.py"), opml, "--stats"])
        print("   重复标题卡点：", flush=True)
        rc = rc or subprocess.run(
            [sys.executable, str(ROOT / "tools/qa-checks/opml_to_outline.py"), opml, "--check"]
        ).returncode
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=["preflight", "design", "review", "whitebox", "deliver"])
    ap.add_argument("--report-file", action="append", default=[])
    ap.add_argument("--defect-file", action="append", default=[])
    ap.add_argument("--opml")
    ap.add_argument("--workflow-manifest", help="本轮场景、用例和阶段证据清单，design/review/whitebox/deliver 必传")
    ap.add_argument("--fetch", action="store_true", help="preflight 时顺带 git fetch")
    args = ap.parse_args()

    if args.stage in {"design", "review", "whitebox"}:
        return _run_workflow_check(args.workflow_manifest, args.stage)

    if args.stage == "deliver" and _run_workflow_check(args.workflow_manifest, "deliver"):
        return 1

    if args.stage == "preflight":
        return cmd_preflight(args.fetch)
    if args.stage == "deliver":
        return cmd_deliver(args.report_file, args.opml, args.workflow_manifest, args.defect_file)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
