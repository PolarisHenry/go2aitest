"""Tests for md2opml.py and opml_to_outline.py."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MD2OPML = ROOT / "skills/qa-case-export/md2opml.py"
OUTLINE = ROOT / "tools/qa-checks/opml_to_outline.py"

SAMPLE_MD = """# 示例测试集

## 一、主流程
### 订单列表
#### 创建订单
##### 🟥P0 | TC-01 正常创建订单
###### 前置
####### 测试店铺存在可售 SKU-001
###### 步骤
####### 提交创建订单请求
###### 预期
####### 返回状态=待支付
"""


class OpmlToolsTest(unittest.TestCase):
    def test_md2opml_and_outline_check_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            md_path = tmp_dir / "cases.md"
            opml_path = tmp_dir / "cases.opml"
            md_path.write_text(SAMPLE_MD, encoding="utf-8")

            conv = subprocess.run([sys.executable, str(MD2OPML), str(md_path), str(opml_path)], capture_output=True, text=True)
            self.assertEqual(0, conv.returncode, conv.stderr)
            self.assertTrue(opml_path.exists())

            chk = subprocess.run([sys.executable, str(OUTLINE), str(opml_path), "--check"], capture_output=True, text=True)
            self.assertEqual(0, chk.returncode, chk.stdout + chk.stderr)
            self.assertIn("无重复标题根节点", chk.stdout)

            stats = subprocess.run([sys.executable, str(OUTLINE), str(opml_path), "--stats"], capture_output=True, text=True)
            self.assertEqual(0, stats.returncode, stats.stderr)
            self.assertIn("合计：1 条用例", stats.stdout)

    def test_duplicate_root_title_is_rejected(self):
        dup_opml = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>示例测试集</title></head>
  <body>
    <outline text="示例测试集">
      <outline text="一、主流程">
        <outline text="🟥P0 | TC-01 用例"/>
      </outline>
    </outline>
  </body>
</opml>
"""
        with tempfile.TemporaryDirectory() as tmp:
            opml_path = Path(tmp) / "dup.opml"
            opml_path.write_text(dup_opml, encoding="utf-8")
            chk = subprocess.run([sys.executable, str(OUTLINE), str(opml_path), "--check"], capture_output=True, text=True)
            self.assertEqual(1, chk.returncode)
            self.assertIn("显示两次", chk.stderr)


if __name__ == "__main__":
    unittest.main()
