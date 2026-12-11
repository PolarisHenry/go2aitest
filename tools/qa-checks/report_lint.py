#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试报告 Lint（把报告质量规范转化为可执行的自动化门禁）

用途：交付前检查报告结构、结论与缺陷表计数一致性、业务影响证据来源、未闭环用例跟进、回归依据与正文表达质量。

用法：
  python3 tools/qa-checks/report_lint.py deliverables/reports/xxx-测试报告.md
  python3 tools/qa-checks/report_lint.py deliverables/reports/xxx-测试报告.md --json

退出码：0 = 通过（可能含 WARN）；1 = 存在 ERROR（规范缺失或自相矛盾）。
"""
import argparse
import json
import re
import sys
from pathlib import Path

# 业务影响里出现高风险词时，上下文应标注证据来源
IMPACT_KEYWORDS = ["OCR", "扫码", "扫描", "识别", "客户投诉", "投诉", "导致", "无法使用", "事故", "资损"]
EVIDENCE_TAGS = ["[需求", "【需求", "需求 §", "需求§", "[实测", "【实测", "[推断", "【推断", "待确认", "待真机"]

REQUIRED_HEADER_PATTERNS = [
    (r"需求文档|需求原文|规格说明", "报告头缺少需求文档或规格说明链接"),
    (r"测试环境", "报告头缺少测试环境"),
    (r"测试日期", "报告头缺少测试日期"),
    (r"测试用例", "报告头缺少测试用例引用"),
    (r"分支", "报告头缺少分支信息（每个受测仓库都应记录）"),
    (r"\bHEAD\b|commit", "报告头缺少 HEAD commit（无法确认受测版本）"),
]
REQUIRED_SECTIONS = [
    (r"覆盖矩阵|条款.*矩阵|需求条款", "缺少「需求条款 → 测试覆盖矩阵」"),
    (r"交付|凭证|证据", "缺少「交付物/实测凭证」章节"),
]

# 缺陷表兼容两种常见行格式：
# 1) 本地编号行：| BUG-1 | ... 或 | ISSUE-1 | ... 或 | PF-1 | ...
# 2) 带链接的编号行：| 1 | [#123](https://...) | ... 或 | 1 | [PROJ-123](https://...) | ...
DEFECT_ROW = re.compile(
    r"^\|\s*\*{0,2}(?:(BUG-\d+|ISSUE-\d+|PF-\d+)|\d+\s*\|\s*\[((?:#|[A-Z][A-Z0-9_-]*-)\d+)\]\([^)\n]*\))\*{0,2}\s*\|",
    re.M,
)

# 通用 Issue 追踪链接识别（GitHub / GitLab / Jira / Linear / 通用 HTTPS 工单链接）
ISSUE_LINK_RE = re.compile(
    r"https?://[^\s)|>]+(?:/issues?/\d+|/browse/[A-Z][A-Z0-9_-]*-\d+|/issue(?:/detail)?/\d+)"
)


def _defect_id(match: "re.Match[str]") -> str:
    """从 DEFECT_ROW 匹配结果提取单据标识。"""
    return match.group(1) or match.group(2)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    p = Path(args.report)
    text = p.read_text(encoding="utf-8")
    errors, warns = [], []

    # 1) 报告头要素
    head = text[:3000]
    for pat, msg in REQUIRED_HEADER_PATTERNS:
        if not re.search(pat, head):
            errors.append(msg)

    # 1.5) 同名 H1 拦截：交付 Markdown 首行 H1 不得与文件名重复
    m_first = re.search(r"^#\s+(.+?)\s*$", text, re.M)
    if m_first:
        stem = re.sub(r"[\s-]+", "", p.stem)
        h1 = re.sub(r"[\s-]+", "", m_first.group(1))
        if stem and (stem == h1 or stem in h1 or h1 in stem):
            errors.append(f"首行 H1「{m_first.group(1)}」与文件名重复：同步文档平台时会导致标题重复，请删除或改写首行 H1")

    # 2) 必备章节
    for pat, msg in REQUIRED_SECTIONS:
        if not re.search(pat, text):
            errors.append(msg)

    # 3) 结论里的缺陷计数 vs 缺陷表行数
    conclusion = "\n".join(l for l in text.splitlines() if "结论" in l)
    cnts = {}
    for lvl in ("P0", "P1", "P2", "P3"):
        found = re.findall(rf"(\d+)\s*个\s*{lvl}", conclusion)
        cnts[lvl] = int(found[0]) if found else 0

    rows = DEFECT_ROW.findall(text)
    table_lvls = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    for line in text.splitlines():
        if DEFECT_ROW.match(line):
            m = re.search(r"(P[0-3])", line)
            if m:
                table_lvls[m.group(1)] += 1
    declared = sum(v for v in cnts.values() if v)
    if declared and declared != len(rows):
        errors.append(f"结论声明的缺陷数（{declared}）与缺陷表行数（{len(rows)}）不一致，请核对")
    for lvl, n in cnts.items():
        if n and table_lvls[lvl] != n:
            warns.append(f"结论称 {n} 个 {lvl}，但缺陷表里 {lvl} 行数为 {table_lvls[lvl]}，请核对（含已撤回条目标注）")

    # 4) 缺陷行必须有归属与追踪单据或明确处置状态
    issue_refs = []
    for line in text.splitlines():
        m_row = DEFECT_ROW.match(line)
        if m_row:
            bug = _defect_id(m_row)
            if not re.search(r"前端|后端|前端\+后端|配置|运维|客户端|移动端", line):
                warns.append(f"{bug} 未标注归属（前端/后端/配置等）")
            m_link = ISSUE_LINK_RE.search(line)
            if m_link:
                issue_refs.append(m_link.group(0))
            elif not re.search(r"https?://[^\s)|>]+|待提单|已撤|已撤回|本地记录", line):
                warns.append(f"{bug} 缺少缺陷跟踪单链接，也未标注「待提单/已撤回/本地记录」")

    # 5) 业务影响必须有证据来源标注
    for kw in IMPACT_KEYWORDS:
        for m in re.finditer(kw, text):
            ctx = text[max(0, m.start() - 120): m.start() + 120]
            if not any(tag in ctx for tag in EVIDENCE_TAGS):
                warns.append(f"「{kw}」附近未标注证据来源（应为 [需求 §x] / [实测复现] / [推断待确认]）")
                break

    # 6) 未闭环用例跟进纪律：含「需环境验证/待真机实测」时必须列出可执行触发条件
    pending_pat = re.compile(r"需环境验证|待真机实测")
    if pending_pat.search(text):
        fm = re.search(r"#+[^\n]*?待真机实测[^\n]*\n(.*?)(?=\n#+ |\Z)", text, re.S)
        if not fm:
            errors.append("报告含「需环境验证/待真机实测」用例，但缺少「待真机实测」跟进章节")
        else:
            section = fm.group(1)
            if not re.search(r"部署|环境|账号|触发|同步|API|SQL|页面|数据", section):
                warns.append("「待真机实测」章节未见可执行触发条件（应注明：所需环境/数据/触发方式）")
            if len(section.strip()) < 60:
                errors.append("「待真机实测」章节内容过短，需为每条未闭环用例写明验证条件")

    # 7) 回归报告必须有「回归范围选择依据」
    if "回归" in p.name or "第2轮" in p.name or "第3轮" in p.name:
        if not re.search(r"回归范围|范围选择依据", text):
            errors.append("回归报告缺少「回归范围选择依据」章节（测了什么/为什么/不测什么），见 docs/zh/quality-spec.md §5.5")

    # 8) 自指验证提醒
    if re.search(r"(根据|依据).{0,12}注释.{0,12}(通过|符合)", text):
        warns.append("疑似用代码注释自证结论，请改为锚定独立需求或外部真值（设计稿/真实产物/库表）")

    # 9) 空泛黑话检查
    jargon_blacklist = ["测试导演", "第X态", "终态闭环", "赋能测试", "测试矩阵赋能"]
    for jw in jargon_blacklist:
        if jw in text:
            warns.append(f"报告出现不规范或自造措辞「{jw}」，请改为通俗工程语言（参考 docs/zh/quality-spec.md §7）")

    # 10) 叙述段模板套话 / AI 腔检查（剔除表格行与代码块）
    prose_lines = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or line.lstrip().startswith("|"):
            continue
        prose_lines.append(line)
    prose = "\n".join(prose_lines)
    prose_chars = max(len(re.sub(r"\s", "", prose)), 1)
    ai_flavor = [
        (r"值得(一提|注意)的是", "「值得一提/值得注意的是」"),
        (r"综上(所述)?|总而言之|总的来说", "「综上所述」类收尾"),
        (r"随着[^。，\n]{2,12}(发展|推进|演进|不断)", "「随着……不断发展」"),
        (r"不仅[^。\n]{2,30}(更|还)", "「不仅……更/还」"),
        (r"(显著|大幅|全面)(提升|提高|改善|优化)", "「显著提升」类空泛拔高"),
        (r"展望未来|未来可期|值得期待", "公式化展望"),
        (r"进行(了)?(优化|分析|验证|核对|检查|处理|评估)", "名词化「进行XX」"),
        (r"旨在|致力于|不难看出|由此可见", "元叙述浮词"),
        (r"(首先|其次|最后)[，,]", "机械三连"),
        (r"赋能|抓手|沉淀出|打磨", "空泛黑话"),
    ]
    flavor = [f"{label}×{len(re.findall(pat, prose))}" for pat, label in ai_flavor if re.search(pat, prose)]
    if flavor:
        warns.append("叙述段存在套话/AI 腔残留，建议改为直接陈述事实：" + "、".join(flavor))
    n_bold = len(re.findall(r"\*\*[^*\n]+\*\*", prose))
    if n_bold / prose_chars * 1000 > 12:
        warns.append(f"叙述段加粗密度偏高（千字 {n_bold / prose_chars * 1000:.0f} 处 > 12）：只给关键结论加粗")
    n_icon = len(re.findall(r"[✅❌⚠🚨⛔]", prose))
    if n_icon / prose_chars * 1000 > 4:
        warns.append(f"叙述段状态图标密度偏高（千字 {n_icon / prose_chars * 1000:.0f} 处 > 4）：图标留给表格与清单，正文用文字表达状态")

    result = {
        "file": str(p),
        "errors": errors,
        "warnings": warns,
        "defect_rows": len(rows),
        "level_count": table_lvls,
        "issue_refs": issue_refs,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print(f"== 报告 Lint：{p.name} ==")
        print(f"   缺陷表行数：{len(rows)}  按级别：{table_lvls}")
        if issue_refs:
            print(f"   已关联缺陷单：{', '.join(issue_refs)}")
        for e in errors:
            print(f"   ✗ ERROR  {e}")
        for w in warns:
            print(f"   ! WARN   {w}")
        if not errors and not warns:
            print("   ✓ 全部通过")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
