#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OPML 测试用例 → 缩进大纲文本 & 结构校验（通用思维导图校对/防重名根节点）

用法：
  # 1) 输出完整大纲（可整篇粘贴到思维导图根节点）
  python3 tools/qa-checks/opml_to_outline.py deliverables/test_case/xxx-测试用例.opml -o .tmp/outline.txt

  # 2) 只输出某个分组的完整子树（用于往已有分组节点下粘贴）
  python3 tools/qa-checks/opml_to_outline.py deliverables/test_case/xxx.opml --group "列表展示与搜索筛选"

  # 3) 分组标题改名（opml 里的分组名 → 大纲里的标题）
  python3 tools/qa-checks/opml_to_outline.py deliverables/test_case/xxx.opml --map map.json

  # 4) 校对：比对各分组用例条数（防止粘贴漏项）
  python3 tools/qa-checks/opml_to_outline.py deliverables/test_case/xxx.opml --stats

  # 5) 交付前卡点：body 顶层不得再放与文档标题同名的根节点
  #    （否则导入 XMind / MindNode / 思维笔记后标题会显示两次）
  python3 tools/qa-checks/opml_to_outline.py deliverables/test_case/xxx.opml --check
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

PRIORITY_PREFIXES = ("🟥", "🟧", "🟨", "🟦")


def load_group_map(path: Optional[str]) -> dict:
    if not path:
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def is_case(node: ET.Element) -> bool:
    t = (node.get("text") or "").strip()
    return bool(t) and (t[0] in PRIORITY_PREFIXES or "|" in t)


def has_text(node: ET.Element) -> bool:
    return bool((node.get("text") or "").strip())


def head_title(root: ET.Element) -> str:
    el = root.find("head/title")
    return (el.text or "").strip() if el is not None else ""


def resolve_groups(root: ET.Element) -> list[ET.Element]:
    """取「分组」节点列表，兼容两种 body 结构：

    * 新版（正确）：body 顶层直接是各分组 —— `<outline text="一、…">`
    * 旧版（会导致导入思维导图后标题重复）：body 顶层是一个与文档标题同名的根节点
    """
    body = root.find("body")
    if body is None:
        return []
    tops = [o for o in body if has_text(o)]
    if len(tops) != 1 or is_case(tops[0]):
        return tops
    top_text = (tops[0].get("text") or "").strip()
    title = head_title(root)
    kids = [k for k in tops[0] if has_text(k)]
    return kids if (kids and title and top_text == title) else tops


def check_no_dup_title(root: ET.Element) -> list[ET.Element]:
    """交付前卡点：body 顶层不得再放一个与文档标题同名的根节点（导入后标题会显示两次）。"""
    title = head_title(root)
    body = root.find("body")
    tops = [o for o in body if has_text(o)] if body is not None else []
    return [o for o in tops if (o.get("text") or "").strip() == title]


def find_cases(node: ET.Element) -> list[ET.Element]:
    """递归取出子树里所有用例节点（分组/子分组可能有多层）。"""
    out: list[ET.Element] = []
    for child in node:
        if not has_text(child):
            continue
        if is_case(child):
            out.append(child)
        else:
            out.extend(find_cases(child))
    return out


def count_nodes(node: ET.Element) -> int:
    return sum(1 + count_nodes(c) for c in node if has_text(c))


def case_node_count(case: ET.Element) -> int:
    """1 个用例的节点数 = 标题 1 + 每个（前置/步骤/预期）节各 1 + 其下条目数"""
    n = 1
    for sec in case:
        n += 1 + len(list(sec))
    return n


def collect_tree_lines(node: ET.Element, base: int) -> list[str]:
    """Render every text-bearing descendant without flattening subgroups or sections."""
    lines = []
    for child in node:
        if not has_text(child):
            continue
        lines.append("\t" * base + (child.get("text") or "").strip().replace("\n", " "))
        lines.extend(collect_tree_lines(child, base + 1))
    return lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("opml")
    ap.add_argument("-o", "--out", help="输出文件（默认 stdout）")
    ap.add_argument("--group", help="输出该分组完整子树（名称前缀匹配）；分组直接子节点为 0 缩进")
    ap.add_argument("--map", dest="mapfile", help="分组标题映射 JSON")
    ap.add_argument("--stats", action="store_true", help="只打印各分组用例条数")
    ap.add_argument("--check", action="store_true",
                    help="交付前卡点：body 顶层不得再放与文档标题同名的根节点（否则导入思维导图标题重复）")
    args = ap.parse_args()

    root = ET.parse(args.opml).getroot()
    groups = resolve_groups(root)
    if not groups:
        print("✗ 解析失败：未找到用例分组节点", file=sys.stderr)
        return 1
    gmap = load_group_map(args.mapfile)

    if args.check:
        dup = check_no_dup_title(root)
        title = head_title(root)
        print(f"  文档标题(head/title)：{title or '(空)'}")
        print(f"  body 顶层节点：{len(groups)} 个 → " + " / ".join((g.get('text') or '') for g in groups[:3]) + (" …" if len(groups) > 3 else ""))
        if dup:
            print("  ✗ body 顶层存在与文档标题同名的根节点：导入思维导图后标题会显示两次", file=sys.stderr)
            print("    修法：删掉这一层根节点，让分组直接做 body 顶层；重新生成用 md2opml.py。", file=sys.stderr)
            return 1
        print("  ✓ 无重复标题根节点")
        return 0

    if args.stats:
        total_cases = 0
        total_nodes = 0
        for g in groups:
            cases = find_cases(g)
            case_nodes = sum(case_node_count(c) for c in cases)
            all_nodes = 1 + count_nodes(g)
            total_cases += len(cases)
            total_nodes += all_nodes
            extra = all_nodes - 1 - case_nodes
            hint = f"（另有 {extra} 个分组/说明节点）" if extra else ""
            print(f"  {g.get('text')}: {len(cases)} 条用例 / {all_nodes} 节点{hint}")
        print(f"合计：{total_cases} 条用例 / {total_nodes} 节点（含分组标题）")
        return 0

    if args.group:
        hit = [g for g in groups if (g.get("text") or "").startswith(args.group)]
        if not hit:
            print(f"✗ 未找到分组：{args.group}", file=sys.stderr)
            print("  可用分组：" + " / ".join(g.get("text", "") for g in groups), file=sys.stderr)
            return 1
        lines = []
        for g in hit:
            lines += collect_tree_lines(g, 0)
        text = "\n".join(lines) + "\n"
    else:
        lines = []
        for g in groups:
            lines.append(gmap.get(g.get("text"), g.get("text")))
            lines += collect_tree_lines(g, 1)
        text = "\n".join(lines) + "\n"

    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"✓ 已写出 {args.out}（{len(text.splitlines())} 行）")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
