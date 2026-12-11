#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用缺陷草稿规范校验器（Defect Draft Linter & Template）

核心规则：
1. 强制双层描述结构（docs/zh/quality-spec.md §8.3）：
   - ### 业务描述（面向产品/业务：问题描述、业务影响、预期表现、问题截图）
   - ### 技术分析（面向研发：技术根因、代码定位、复现步骤、服务报错日志、修复建议、归属）
2. 业务影响来源标注（docs/zh/quality-spec.md §8.1）：必须包含 [需求 §x] / [实测复现] / [推断待确认]
3. 标题与业务描述区禁用内部技术黑话（接口路径、表名字段名、SQL、异常堆栈、NULL），将其留在技术分析层

用法：
  python3 tools/qa-checks/defect_lint.py template
  python3 tools/qa-checks/defect_lint.py validate-draft --desc-file .tmp/bug.md --title "【模块】【端】..."
"""
import argparse
import json
import re
import sys
from pathlib import Path

CLASSIFICATION_CHOICES = ["server", "fe", "ios", "android", "general"]

TEMPLATE_MARKDOWN = """### 业务描述
- **问题描述**：用页面或单据上的名称，写清在哪一步遇到了什么。查数发现的问题写明核对的范围和差异。
- **业务影响**：从 [需求 §x]、[实测复现]、[推断待确认] 中选与这句话相符的一项。写清影响哪一步操作或哪项数据，范围以证据为准。
- **预期表现**：按同一条件写出本应看到的结果。有金额、数量或状态差异时，把实际值和期望值说清。
- **问题截图**：（界面实测缺陷必须附带标红截图；纯数据/后端缺陷若无界面请注明「纯后端/数仓缺陷，无界面」）

### 技术分析
- **技术根因**：写有证据支持的原因。原因尚未查明时，写“待确认”，并列出已取得的线索。
- **代码定位**：文件路径与行号、相关表名与字段。
- **复现步骤**：
  1. 写明入口和触发条件。
  2. 按顺序写出实际操作或查数条件。
  3. 写明在哪一步能看到差异。仅由代码发现时，标明“待验证步骤”。
- **服务报错日志**：（后端报错填写 TraceID / 错误堆栈 / SQL 报错 / 关键上下文日志；无日志时写明原因）
- **修复建议**：说明建议修改的位置和处理方式。
- **归属**：前端 / 后端
"""

REQUIRED_FIELDS_SCHEMA = [
    ("### 业务描述", "缺少顶级章节：### 业务描述"),
    ("问题描述", "业务描述缺少：- **问题描述**"),
    ("业务影响", "业务描述缺少：- **业务影响**"),
    ("预期表现", "业务描述缺少：- **预期表现**"),
    ("问题截图", "业务描述缺少：- **问题截图**"),
    ("### 技术分析", "缺少顶级章节：### 技术分析"),
    ("技术根因", "技术分析缺少：- **技术根因**"),
    ("代码定位", "技术分析缺少：- **代码定位**"),
    ("复现步骤", "技术分析缺少：- **复现步骤**"),
    ("服务报错日志", "技术分析缺少：- **服务报错日志**"),
    ("修复建议", "技术分析缺少：- **修复建议**"),
    ("归属", "技术分析缺少：- **归属**"),
]

_PLAIN_LANG_PATTERNS = [
    ("接口路径", re.compile(r"(?<![A-Za-z0-9:/])(?:GET|POST|PUT|DELETE|PATCH)\s+/[A-Za-z0-9_./-]+|(?<![A-Za-z0-9:/])/(?:api|v\d+|views|admin|rpc)/[A-Za-z0-9_./-]+")),
    ("库表名或数仓层术语", re.compile(r"(?<![A-Za-z0-9_])(?:t|dws|dwd|ods|ads|dim)_[a-z][a-z0-9_]*\b|\b(?:DWS|DWD|ODS)\b")),
    ("代码/数据库字段名", re.compile(r"\b[a-z]{2,}(?:_[a-z0-9]+)+\b")),
    ("代码函数或异常名", re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]*\(\)|\b(?:[A-Z][A-Za-z0-9]+Exception|TypeError|ReferenceError|KeyError|ValueError)\b")),
    ("SQL或空值字面量", re.compile(r"(?<![A-Za-z])NULL(?![A-Za-z])")),
    ("SQL语句片段", re.compile(r"\b(?:SELECT\s+.+?\s+FROM|INSERT\s+INTO|UPDATE\s+[A-Za-z0-9_`]+\s+SET|DELETE\s+FROM)\b", re.IGNORECASE)),
]
_TITLE_INTERNAL_REF_RE = re.compile(r"\bPRD\s*§|\bL-\d{3}\b")


def extract_markdown_title(desc_text):
    """提取 ### 业务描述 之前的首个 Markdown 一级标题作为默认缺陷标题。"""
    prefix = desc_text.split("### 业务描述", 1)[0]
    for raw_line in prefix.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# ") and not line.startswith("##"):
            title = line[2:].strip()
            return title or None
        break
    return None


def _clean_business_text(text):
    """移除图片链接、注释、来源标签与模板字段名，避免正文扫描误报。"""
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    cleaned = re.sub(r"\[(?:需求|实测|推断)[^\]]*\]", " ", cleaned)
    cleaned = re.sub(r"###\s*业务描述|-?\s*\*\*(?:问题描述|一句话概述|业务影响|预期表现|问题截图)\*\*[：:]?", " ", cleaned)
    return cleaned


def _extract_business_section(desc_text):
    """提取 ### 业务描述 到 ### 技术分析 之间的内容。"""
    if "### 业务描述" not in desc_text:
        return ""
    after = desc_text.split("### 业务描述", 1)[1]
    if "### 技术分析" in after:
        return after.split("### 技术分析", 1)[0]
    return after


def validate_plain_language(title=None, desc_text=""):
    """校验标题和业务描述是否使用业务大白话，拦截代码/库表/接口等技术黑话。"""
    errors = []
    targets = []
    if title:
        targets.append(("标题", title, True))
    business_body = _clean_business_text(_extract_business_section(desc_text))
    if business_body.strip():
        targets.append(("业务描述", business_body, False))

    for location, text, check_internal_ref in targets:
        hits = []
        if check_internal_ref:
            m_ref = _TITLE_INTERNAL_REF_RE.search(text)
            if m_ref:
                hits.append(f"内部编号({m_ref.group(0)})")
        for label, pattern in _PLAIN_LANG_PATTERNS:
            m = pattern.search(text)
            if m:
                hits.append(f"{label}({m.group(0)})")
        if hits:
            errors.append(
                f"{location}包含技术术语（{', '.join(hits)}）：请改为页面或业务上的大白话，"
                "把接口、表名字段名、SQL、异常名或 NULL 移到 ### 技术分析"
            )
    return errors


def validate_description(desc_text, classification=None, has_image_arg=False):
    """校验缺陷描述文本是否符合双层结构与证据标注规范。"""
    errors = []
    warnings = []

    for marker, err_msg in REQUIRED_FIELDS_SCHEMA:
        if marker == "问题描述" and "一句话概述" in desc_text:
            continue
        if marker not in desc_text:
            errors.append(err_msg)

    if "问题截图" in desc_text:
        has_real_image = bool(re.search(r"!\[.*?\]\(.*?\)", desc_text)) or has_image_arg
        is_fe = classification == "fe" or "归属**：前端" in desc_text or "归属**：fe" in desc_text
        is_backend_exempt = any(kw in desc_text for kw in ["无界面", "纯后端", "纯数据", "数仓缺陷"])

        if is_fe and not has_real_image and not is_backend_exempt:
            errors.append("业务描述 [问题截图] 违规：前端缺陷必须附带标红实测截图（Markdown 图片链接）或说明无界面原因")

    if "业务影响" in desc_text:
        impact_match = re.search(r"业务影响(?:\*\*)?[：:]\s*([^\n]+)", desc_text)
        if impact_match:
            impact_val = impact_match.group(1)
            source_tag_found = any(tag in impact_val for tag in ["[需求", "[实测", "[推断"])
            if not source_tag_found:
                errors.append("业务影响缺少来源标注：必须显式标注 [需求 §x] / [实测复现] / [推断待确认]，严禁把推断写成事实")

    if re.search(r"\\u[0-9a-fA-F]{4}", desc_text):
        warnings.append("描述内容疑似包含 \\uXXXX 字面转义字符串，写入工单系统时可能导致乱码")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("template", help="输出双层缺陷描述标准模板")

    p_val = sub.add_parser("validate-draft", help="校验缺陷草稿结构与业务大白话规范")
    p_val.add_argument("--desc-file", type=Path, required=True, help="缺陷描述 Markdown 文件路径")
    p_val.add_argument("--title", help="可选：缺陷标题")
    p_val.add_argument("--classification", choices=CLASSIFICATION_CHOICES, help="可选：缺陷端分类")
    p_val.add_argument("--has-image", action="store_true", help="外部传入附件截图时标记为已附截图")
    p_val.add_argument("--json", action="store_true")

    args = parser.parse_args()
    if args.command == "template":
        print(TEMPLATE_MARKDOWN)
        return 0

    desc_text = args.desc_file.read_text(encoding="utf-8")
    errors, warnings = validate_description(
        desc_text,
        classification=args.classification,
        has_image_arg=args.has_image,
    )
    title = args.title if args.title is not None else extract_markdown_title(desc_text)
    errors.extend(validate_plain_language(title=title, desc_text=desc_text))

    result = {
        "file": str(args.desc_file),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"== 缺陷草稿检查：{args.desc_file.name} ==")
        for e in errors:
            print(f"   ✗ ERROR  {e}")
        for w in warnings:
            print(f"   ! WARN   {w}")
        if not errors and not warnings:
            print("   ✓ 结构与语言规范全部通过")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
