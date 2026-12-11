#!/usr/bin/env python3
"""Markdown heading hierarchy -> OPML (universal mind-map export: XMind / MindNode / FreeMind / Feishu Mindnote).

The 7# level (####### text) is a child of the preceding 6# level (###### text).
A 6# node with no children gets the line text directly.
Empty 6# nodes (only "前置", "步骤", "预期") get their 7# children as content.

根节点规则：文档标题只写进 <head><title>，body 里不再放同名根节点。
多数思维导图工具导入 OPML 时会自动以文档名或文件名作为中心主题，body 若再放同名 outline，
导入后会出现两个一模一样的标题节点。因此 body 顶层直接为各业务分组。

Usage:
    python3 md2opml.py <input.md> [output.opml]
"""

import html
import os
import re
import sys


def parse_markdown(text):
    """Parse markdown into tree. 7# lines are content children of 6# group nodes.
    Empty 6# groups swallow their 7# children — the 7# text becomes direct children of the 5# parent.
    """
    lines = text.strip().split("\n")

    first = lines[0]
    m0 = re.match(r"^#\s+(.+)$", first)
    root_title = m0.group(1).strip() if m0 else "TestCases"
    root = {"title": re.sub(r"^[\d.]+\s*", "", root_title), "children": [], "level": 0}

    stack = [(0, root)]
    last_h6 = None

    for line in lines[1:]:
        m = re.match(r"^(#{1,7})\s+(.+)$", line)
        if not m:
            continue
        hashes = m.group(1)
        level = len(hashes)
        title = re.sub(r"^[\d.]+\s*", "", m.group(2).strip())

        if level == 7:
            if last_h6 and last_h6.get("_group"):
                child = {"title": title, "children": [], "level": 7}
                last_h6["children"].append(child)
            continue

        while stack and stack[-1][0] >= level:
            node = stack[-1][1]
            if node.get("level") == 6:
                last_h6 = node
            stack.pop()

        node = {"title": title, "children": [], "level": level}

        if level == 6:
            stripped = title.strip()
            is_group = stripped in ("前置", "步骤", "预期") or not stripped
            node["_group"] = is_group
            last_h6 = node
        else:
            last_h6 = None

        if stack:
            stack[-1][1]["children"].append(node)
        stack.append((level, node))

    def flatten_empty(node):
        new_children = []
        for child in node.get("children", []):
            flatten_empty(child)
            if child.get("_group") and not child.get("children"):
                continue
            new_children.append(child)
        node["children"] = new_children

    flatten_empty(root)
    return root


def to_opml(node, indent=0):
    prefix = "    " * indent
    title_esc = html.escape(node["title"], quote=True)
    children = node.get("children", [])
    if not children:
        return f'{prefix}<outline text="{title_esc}"/>\n'
    return (
        f'{prefix}<outline text="{title_esc}">\n'
        + "".join(to_opml(c, indent + 1) for c in children)
        + f"{prefix}</outline>\n"
    )


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 md2opml.py <input.md> [output.opml]")
        sys.exit(1)
    input_file = sys.argv[1]
    if len(sys.argv) >= 3 and not sys.argv[2].startswith("--"):
        output_file = sys.argv[2]
    else:
        output_file = os.path.splitext(input_file)[0] + ".opml"

    with open(input_file, "r", encoding="utf-8") as f:
        md_text = f.read()

    tree = parse_markdown(md_text)
    tops = tree["children"] or [tree]
    opml_body = "".join(to_opml(c, indent=1) for c in tops)
    title_esc = html.escape(tree["title"], quote=True)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<opml version="2.0">\n'
        f"  <head>\n    <title>{title_esc}</title>\n  </head>\n"
        f"  <body>\n{opml_body}  </body>\n"
        "</opml>\n"
    )
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"Written {output_file} ({os.path.getsize(output_file)} bytes)")


if __name__ == "__main__":
    main()
