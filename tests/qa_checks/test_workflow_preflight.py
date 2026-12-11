"""Local integration checks: stage gates run before legacy/external checks."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[2] / "tools/qa-checks/qa_preflight.py"
spec = importlib.util.spec_from_file_location("workflow_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class WorkflowPreflightTest(unittest.TestCase):
    def setUp(self):
        self.output = contextlib.redirect_stdout(io.StringIO())
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)

    def test_missing_manifest_does_not_invoke_tools(self):
        with mock.patch.object(preflight.subprocess, "run") as run:
            self.assertEqual(1, preflight._run_workflow_check(None, "deliver"))
        run.assert_not_called()

    def test_selected_stage_requires_completion(self):
        with mock.patch.object(preflight.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertEqual(0, preflight._run_workflow_check("workflow.json", "review"))
        argv = run.call_args.args[0]
        self.assertIn("--require-complete", argv)
        self.assertIn("--require-design-quality", argv)
        self.assertIn("--require-system-context", argv)
        self.assertEqual("review", argv[argv.index("--stage") + 1])
        self.assertEqual("workflow.json", argv[argv.index("--manifest") + 1])
        self.assertEqual(30, run.call_args.kwargs["timeout"])

    def test_checker_failure_or_unavailability_blocks(self):
        with mock.patch.object(preflight.subprocess, "run", return_value=mock.Mock(returncode=1)):
            self.assertEqual(1, preflight._run_workflow_check("workflow.json", "whitebox"))
        for error in (OSError("runner missing"), subprocess.TimeoutExpired("runner", 30)):
            with self.subTest(error=error), mock.patch.object(preflight.subprocess, "run", side_effect=error):
                self.assertEqual(1, preflight._run_workflow_check("workflow.json", "whitebox"))

    def test_deliver_stops_before_browser_or_external_calls(self):
        with mock.patch.object(preflight, "_run_workflow_check", return_value=1), \
                mock.patch.object(preflight, "_run_browser_lifecycle_check") as browser, \
                mock.patch.object(preflight.subprocess, "run") as run:
            self.assertEqual(1, preflight.cmd_deliver(["report.md"], "cases.opml", workflow_manifest="workflow.json"))
        browser.assert_not_called()
        run.assert_not_called()

    def test_stage_cli_runs_workflow_check(self):
        for stage in ("design", "review", "whitebox", "deliver"):
            with self.subTest(stage=stage), \
                    mock.patch.object(sys, "argv", [str(SCRIPT), "--stage", stage, "--workflow-manifest", "missing.json"]), \
                    mock.patch.object(preflight, "_run_workflow_check", return_value=1) as check:
                self.assertEqual(1, preflight.main())
                check.assert_called_once_with("missing.json", stage)


if __name__ == "__main__":
    unittest.main()
