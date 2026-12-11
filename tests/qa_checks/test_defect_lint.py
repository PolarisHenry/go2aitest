"""Unit tests for dual-layer structure and plain-language checks in defect_lint.py."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/qa-checks/defect_lint.py"
spec = importlib.util.spec_from_file_location("defect_lint", SCRIPT)
defect_lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(defect_lint)


GOOD_DESC = """### 业务描述
- **问题描述**：在优惠券列表页面批量核销超过 100 张优惠券时，点击【批量核销】后弹窗直接关闭，页面没有展示任何上限提示。
- **业务影响**：[实测复现] 影响运营人员在页面操作批量核销，无法得知超限请求已被拒绝。
- **预期表现**：勾选 101 张优惠券点击【批量核销】后，应展示错误提示“单次最多支持核销 100 张优惠券”。
- **问题截图**：![问题截图](https://example.invalid/assets/coupon-limit.png)

### 技术分析
- **技术根因**：后端接口 `/api/v1/coupons/batch_redeem` 返回错误码 `40001`，但前端弹窗回调未处理非 0 业务错误码且 `t_coupon_record` 更新前缺少前置提示。
- **代码定位**：`repos/frontend/web-admin/src/views/coupon/BatchModal.vue#L42`
- **复现步骤**：
  1. 进入优惠券列表选择 101 张未核销优惠券。
  2. 点击批量核销确认，观察 `SELECT * FROM t_coupon_record` 返回未更新，前端抛 `NullPointerException` 兜底日志。
- **服务报错日志**：无服务端异常堆栈
- **修复建议**：在弹窗确认回调中检查业务状态码并展示后端提示文案
- **归属**：前端
"""


class DefectLintTest(unittest.TestCase):
    def test_plain_language_passes_with_technical_details_in_tech_section(self):
        title = "【优惠券】【前端】批量核销超过上限时未拦截且缺少错误提示"
        self.assertEqual([], defect_lint.validate_plain_language(title=title, desc_text=GOOD_DESC))
        errs, _ = defect_lint.validate_description(GOOD_DESC, classification="fe")
        self.assertEqual([], errs)

    def test_title_jargon_is_rejected(self):
        bad_titles = [
            "【运营看板】【数仓建模】PRD§2.3库存全套指标全为NULL",
            "【订单】【后端】/api/v1/order/create 返回报错",
            "【商品】【数据库】t_product_sku 的 is_enabled 字段异常",
            "【库存】【前端】点击保存触发 NullPointerException",
        ]
        for title in bad_titles:
            with self.subTest(title=title):
                errs = defect_lint.validate_plain_language(title=title, desc_text=GOOD_DESC)
                self.assertTrue(errs, f"Expected error for title: {title}")

    def test_business_section_jargon_is_rejected(self):
        bad_snippets = [
            "在数仓 DWS 表里库存指标全为 NULL。",
            "调用 /api/v1/order/list 时返回异常。",
            "商品表 t_order_item 的 order_status 状态没更新。",
            "点击提交后抛出 NullPointerException 或 getOrderList() 失败。",
            "后台执行 SELECT * FROM t_order 查不到记录。",
        ]
        for snippet in bad_snippets:
            with self.subTest(snippet=snippet):
                desc = GOOD_DESC.replace(
                    "在优惠券列表页面批量核销超过 100 张优惠券时，点击【批量核销】后弹窗直接关闭，页面没有展示任何上限提示。",
                    snippet,
                )
                errs = defect_lint.validate_plain_language(desc_text=desc)
                self.assertTrue(errs, f"Expected error for business snippet: {snippet}")

    def test_missing_evidence_source_or_fe_screenshot_is_rejected(self):
        no_source = GOOD_DESC.replace("[实测复现] ", "")
        errs, _ = defect_lint.validate_description(no_source, classification="fe")
        self.assertTrue(any("来源标注" in e for e in errs))

        no_img = GOOD_DESC.replace("![问题截图](https://example.invalid/assets/coupon-limit.png)", "（暂无截图）")
        errs, _ = defect_lint.validate_description(no_img, classification="fe")
        self.assertTrue(any("问题截图" in e for e in errs))

    def test_cli_template_and_validate_draft(self):
        tpl = subprocess.run([sys.executable, str(SCRIPT), "template"], capture_output=True, text=True)
        self.assertEqual(0, tpl.returncode)
        self.assertIn("### 业务描述", tpl.stdout)
        self.assertIn("### 技术分析", tpl.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "bug.md"
            draft.write_text(GOOD_DESC, encoding="utf-8")
            ok = subprocess.run(
                [
                    sys.executable, str(SCRIPT), "validate-draft", "--desc-file", str(draft),
                    "--title", "【优惠券】【前端】批量核销超过上限时未拦截",
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(0, ok.returncode, ok.stderr)

            bad = subprocess.run(
                [
                    sys.executable, str(SCRIPT), "validate-draft", "--desc-file", str(draft),
                    "--title", "【运营看板】【数仓】PRD§2.3指标全为NULL",
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(0, bad.returncode)

    def test_cli_auto_extracts_h1_title_when_title_flag_omitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean_draft = Path(tmp) / "clean.md"
            clean_draft.write_text("# 【优惠券】【前端】批量核销超过上限时未拦截\n\n" + GOOD_DESC, encoding="utf-8")
            ok = subprocess.run(
                [sys.executable, str(SCRIPT), "validate-draft", "--desc-file", str(clean_draft)],
                capture_output=True, text=True,
            )
            self.assertEqual(0, ok.returncode, ok.stderr)

            jargon_draft = Path(tmp) / "jargon.md"
            jargon_draft.write_text("# 【订单】【后端】接口 /api/v1/orders 返回 NULL\n\n" + GOOD_DESC, encoding="utf-8")
            bad = subprocess.run(
                [sys.executable, str(SCRIPT), "validate-draft", "--desc-file", str(jargon_draft)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(0, bad.returncode)


if __name__ == "__main__":
    unittest.main()
