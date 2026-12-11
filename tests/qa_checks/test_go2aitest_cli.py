"""Smoke tests for the unified tools/go2aitest.py CLI."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/go2aitest.py"


class Go2AiTestCliTest(unittest.TestCase):
    def test_help_lists_all_subcommands(self):
        res = subprocess.run([sys.executable, str(CLI), "--help"], capture_output=True, text=True)
        self.assertEqual(0, res.returncode)
        for cmd in ("gate", "workflow", "atlas", "report-lint", "defect-lint", "opml", "eval"):
            self.assertIn(cmd, res.stdout)

    def test_eval_baseline_passes(self):
        res = subprocess.run(
            [sys.executable, str(CLI), "eval", "--candidate", str(ROOT / "evals/inventory_sync/baseline-design.json")],
            capture_output=True, text=True,
        )
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIn('"passed": true', res.stdout)

    def test_sample_workflow_linters_pass(self):
        sample = ROOT / "examples/sample-workflow"
        rep = subprocess.run([sys.executable, str(CLI), "report-lint", str(sample / "sample-report.md")], capture_output=True, text=True)
        self.assertEqual(0, rep.returncode, rep.stdout + rep.stderr)

        df = subprocess.run(
            [
                sys.executable, str(CLI), "defect-lint", "validate-draft",
                "--desc-file", str(sample / "sample-defect.md"),
                "--title", "【优惠券】【前端】批量核销超过上限时未拦截且缺少错误提示",
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(0, df.returncode, df.stdout + df.stderr)

        opml = subprocess.run([sys.executable, str(CLI), "opml", "check", str(sample / "sample-cases.opml")], capture_output=True, text=True)
        self.assertEqual(0, opml.returncode, opml.stdout + opml.stderr)


if __name__ == "__main__":
    unittest.main()
