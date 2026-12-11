"""Tests for report_lint.py covering defect rows, issue links, headers, and prose quality."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('report_lint', ROOT / 'tools/qa-checks/report_lint.py')
lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint)

GITHUB_ISSUE = 'https://github.com/example/shop/issues/'
JIRA_ISSUE = 'https://jira.example.com/browse/SHOP-101'


def make_report(defect_rows: str, extra: str = '') -> str:
    return f"""# 示例需求 验收报告

## 0. 报告头

| 项 | 内容 |
|---|---|
| 需求文档 | https://example.com/specs/101 |
| 测试环境 | local-sandbox |
| 测试日期 | 2026-12-10 |
| 测试用例 | 示例-测试用例.opml |
| 分支 | feat/x HEAD commit abc123 |

## 1. 结论

验收暂不通过，待复测。

## 3. 需求条款 → 测试覆盖矩阵

| 条款 | 用例 | 结果 |
|---|---|---|
| R1 | TC-01 | passed |

## 5. 缺陷清单

| # | 缺陷单号 | 缺陷标题 | 严重级 | 责任人 | 状态 | 根因分类 |
|---|---|---|---|---|---|---|
{defect_rows}

## 8. 交付物与实测凭证

证据仅本地。
{extra}
"""


class ReportLintTest(unittest.TestCase):
    def run_lint(self, text: str, filename: str = '示例-测试报告.md') -> dict:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / filename
            p.write_text(text, encoding='utf-8')
            buf = io.StringIO()
            with patch('sys.argv', ['report_lint.py', str(p), '--json']), contextlib.redirect_stdout(buf):
                lint.main()
            return json.loads(buf.getvalue())

    def test_defect_row_matches_local_and_tracker_styles(self):
        gh_row = f'| 1 | [#42]({GITHUB_ISSUE}42) | 【后端】编译失败 | P1 | 张三 | 开启 | 依赖 |'
        jira_row = f'| 1 | [SHOP-101]({JIRA_ISSUE}) | 【后端】参数校验漏判 | P1 | 李四 | 开启 | 校验 |'
        local_row = '| BUG-1 | 【前端】裂图 | P2 | 张三 | 开启 | 样式 |'
        self.assertEqual(lint._defect_id(lint.DEFECT_ROW.match(gh_row)), '#42')
        self.assertEqual(lint._defect_id(lint.DEFECT_ROW.match(jira_row)), 'SHOP-101')
        self.assertEqual(lint._defect_id(lint.DEFECT_ROW.match(local_row)), 'BUG-1')
        self.assertIsNone(lint.DEFECT_ROW.match('| 2 | C-8 | 普通矩阵行 | 后端 | P1 |'))

    def test_tracker_links_extracted_and_counted(self):
        rows = '\n'.join([
            f'| 1 | [#42]({GITHUB_ISSUE}42) | 【产品】【后端】接口空指针 | P1 | 张三 | 开启 | 逻辑 |',
            f'| 2 | [SHOP-101]({JIRA_ISSUE}) | 【库存】【前端】按钮未置灰 | P2 | 李四 | 开启 | 交互 |',
        ])
        r = self.run_lint(make_report(rows))
        self.assertEqual(r['defect_rows'], 2)
        self.assertEqual(r['issue_refs'], [f'{GITHUB_ISSUE}42', JIRA_ISSUE])
        self.assertEqual(r['level_count'], {'P0': 0, 'P1': 1, 'P2': 1, 'P3': 0})
        self.assertEqual([], r['errors'])
        self.assertEqual([], r['warnings'])

    def test_missing_ownership_and_missing_link_warn(self):
        rows = '| BUG-1 | 列表显示异常 | P1 | 张三 | 开启 | 样式 |'
        r = self.run_lint(make_report(rows))
        self.assertEqual(r['defect_rows'], 1)
        self.assertTrue(any('未标注归属' in w for w in r['warnings']))
        self.assertTrue(any('缺少缺陷跟踪单链接' in w for w in r['warnings']))

    def test_duplicate_h1_and_count_mismatch_fail(self):
        bad = make_report('| BUG-1 | 【前端】报错 | P1 | 张三 | 开启 | 本地记录 |')
        bad = bad.replace('# 示例需求 验收报告', '# 示例-测试报告')
        bad = bad.replace('验收暂不通过，待复测。', '结论：共发现 2 个 P1 缺陷。')
        r = self.run_lint(bad, filename='示例-测试报告.md')
        self.assertTrue(any('文件名重复' in e for e in r['errors']))
        self.assertTrue(any('不一致' in e for e in r['errors']))

    def test_pending_item_requires_followup_section(self):
        body = make_report('', extra='\nTC-03 状态：待真机实测。\n')
        r = self.run_lint(body)
        self.assertTrue(any('待真机实测' in e for e in r['errors']))


if __name__ == '__main__':
    unittest.main()
