"""Behavior tests for workflow records; all evidence is synthetic and local."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/qa-checks/workflow_check.py"
spec = importlib.util.spec_from_file_location("workflow_check", SCRIPT)
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class WorkflowCheckTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "manifest.json"
        for filename in ("source.md", "review.md", "run.txt", "receipt.json"):
            (self.root / filename).write_text("Synthetic test fixture only.\n", encoding="utf-8")
        revision = {"backend": "123456789abcdef"}
        self.m = {
            "schema_version": 1, "requirement": "synthetic scenario", "designer": "designer-agent",
            "revisions": revision,
            "sources": [{"id": "SRC", "reference": "source.md"}],
            "coverage_review": {"status": "passed", "reviewer": "independent-reviewer",
                                "evidence": ["EV-R"]},
            "scenarios": [{"id": "SC-1", "title": "Create then cut off then reorder",
                           "source_ids": ["SRC"], "applicable": True, "tags": []}],
            "cases": [{"id": "TC-1", "title": "restore shipping mode",
                       "scenario_ids": ["SC-1"], "source_ids": ["SRC"],
                       "expectation": "After cut off and reorder, preserve online mode before approval",
                       "review": {"status": "passed", "evidence_ids": ["EV-R"]},
                       "whitebox": {"status": "passed", "evidence_ids": ["EV-X"]},
                       "api": {"status": "skipped", "required": False,
                               "reason": "No deployment or external boundary in this synthetic unit test"},
                       "ui": {"status": "skipped", "required": False,
                              "reason": "No user interface in this synthetic unit test"}}],
            "evidence": [{"id": "EV-R", "kind": "review", "reference": "review.md", "revision": revision},
                         {"id": "EV-X", "kind": "execution", "reference": "run.txt", "revision": revision},
                         {"id": "EV-REAL", "kind": "real", "reference": "receipt.json", "revision": revision}]
        }
        self.approve()

    def approve(self):
        self.m["coverage_review"]["design_sha256"] = workflow.design_fingerprint(self.m)

    def check(self, stage="deliver"):
        self.path.write_text(json.dumps(self.m), encoding="utf-8")
        return workflow.check_manifest(self.path, stage)

    def assertError(self, fragment):
        result = self.check()
        self.assertEqual("failed", result["conclusion"], result)
        self.assertTrue(any(fragment in e for e in result["errors"]), result)

    def test_full_local_path_ready(self):
        self.assertEqual("ready", self.check()["conclusion"])

    def test_required_external_uses_real_receipt(self):
        self.m["scenarios"][0]["tags"] = ["external"]
        self.m["cases"][0]["api"] = {"status": "passed", "required": True, "evidence_ids": ["EV-REAL"]}
        self.approve()
        self.assertEqual("ready", self.check()["conclusion"])

    def test_missing_cut_off_case_is_gap(self):
        self.m["scenarios"].append({"id": "SC-CUT", "title": "cut off after platform label",
                                    "source_ids": ["SRC"], "applicable": True})
        self.approve()
        result = self.check()
        self.assertEqual("pending", result["conclusion"])
        self.assertTrue(any("SC-CUT" in gap for gap in result["gaps"]))

    def test_independent_coverage_review_pending_prevents_ready(self):
        # An omitted scenario cannot be inferred by software; the independent review is the gate.
        self.m["coverage_review"] = {"status": "pending"}
        self.assertEqual("pending", self.check("design")["conclusion"])

    def test_designer_cannot_approve_own_coverage(self):
        self.m["coverage_review"]["reviewer"] = " DESIGNER-AGENT "
        self.assertError("independent")

    def test_design_change_invalidates_approval(self):
        self.m["cases"][0]["expectation"] = "a changed expectation"
        self.assertEqual("pending", self.check("design")["conclusion"])

    def test_execution_status_does_not_invalidate_approval(self):
        old = workflow.design_fingerprint(self.m)
        self.m["cases"][0]["whitebox"] = {"status": "blocked", "reason": "No isolated runner"}
        self.assertEqual(old, workflow.design_fingerprint(self.m))

    def test_changed_applicability_reason_invalidates_approval(self):
        self.m["cases"][0]["ui"]["reason"] = "A changed applicability decision"
        self.assertEqual("pending", self.check("design")["conclusion"])

    def test_review_cannot_masquerade_as_execution(self):
        self.m["cases"][0]["whitebox"]["evidence_ids"] = ["EV-R"]
        self.assertError("evidence kind")

    def test_pass_without_evidence_is_error(self):
        self.m["cases"][0]["whitebox"]["evidence_ids"] = []
        self.assertError("at least one id")

    def test_fake_and_empty_local_evidence(self):
        for reference in ("not-created.log", "empty.log", ".", "", "#section"):
            with self.subTest(reference=reference):
                (self.root / "empty.log").touch()
                self.m["evidence"][1]["reference"] = reference
                self.assertEqual("failed", self.check()["conclusion"])

    def test_stale_revision_is_error(self):
        self.m["evidence"][1]["revision"] = {"backend": "abcdef123456789"}
        self.assertError("stale")

    def test_branch_name_is_not_revision(self):
        self.m["revisions"] = {"backend": "master"}
        self.assertError("commit hash")

    def test_duplicate_and_unknown_ids(self):
        self.m["cases"][0]["source_ids"] = ["NOT-A-SOURCE"]
        self.assertError("unknown reference")
        self.m["cases"][0]["source_ids"] = ["SRC"]
        self.m["evidence"].append(copy.deepcopy(self.m["evidence"][0]))
        self.assertError("duplicate id")

    def test_stage_gates_are_progressive(self):
        case = self.m["cases"][0]
        case["review"] = {"status": "pending"}
        case["whitebox"] = {"status": "pending"}
        self.assertEqual("ready", self.check("design")["conclusion"])
        self.assertEqual("pending", self.check("review")["conclusion"])
        case["review"] = {"status": "passed", "evidence_ids": ["EV-R"]}
        self.assertEqual("ready", self.check("review")["conclusion"])
        self.assertEqual("pending", self.check("whitebox")["conclusion"])

    def test_unexecuted_whitebox_is_gap(self):
        self.m["cases"][0]["whitebox"] = {"status": "blocked", "reason": "No isolated DB"}
        self.assertEqual("pending", self.check()["conclusion"])

    def test_non_executable_whitebox_can_skip_with_approved_reason(self):
        self.m["cases"][0]["whitebox"] = {"status": "skipped", "required": False,
                                            "reason": "Copy-only change has no executable logic"}
        self.approve()
        self.assertEqual("ready", self.check()["conclusion"])
        del self.m["cases"][0]["whitebox"]["reason"]
        self.assertError("non-empty string")

    def test_required_whitebox_skipped_is_gap(self):
        self.m["cases"][0]["whitebox"] = {"status": "skipped", "reason": "Only read code so far"}
        self.assertEqual("pending", self.check()["conclusion"])

    def test_external_cannot_skip_or_use_mock_receipt(self):
        self.m["scenarios"][0]["tags"] = ["external"]
        self.approve()
        self.assertError("cannot be disabled")
        self.m["cases"][0]["api"] = {"status": "passed", "required": True, "evidence_ids": ["EV-X"]}
        self.approve()
        self.assertError("evidence kind")

    def test_deployment_and_ui_risk_require_actual_validation(self):
        self.m["scenarios"][0]["tags"] = ["integration", "ui"]
        self.m["cases"][0]["api"] = {"status": "pending"}
        self.m["cases"][0]["ui"] = {"status": "pending"}
        self.approve()
        self.assertEqual("ready", self.check("whitebox")["conclusion"])
        self.assertEqual("pending", self.check()["conclusion"])
        for name in ("api", "ui"):
            self.m["cases"][0][name] = {"status": "passed", "evidence_ids": ["EV-X"]}
        self.assertEqual("ready", self.check()["conclusion"])

    def test_failed_test_is_failed(self):
        self.m["cases"][0]["whitebox"]["status"] = "failed"
        self.assertEqual("failed", self.check()["conclusion"])

    def test_excluded_scenario_requires_reason_and_cannot_have_case(self):
        self.m["scenarios"][0]["applicable"] = False
        self.assertError("exclusion_reason")
        self.m["scenarios"][0]["exclusion_reason"] = "Not supported by confirmed contract"
        self.assertError("excluded scenario")
        self.m["cases"] = []
        self.approve()
        self.assertEqual("ready", self.check()["conclusion"])

    def test_url_is_syntax_only_and_credentials_forbidden(self):
        self.m["evidence"][0]["reference"] = "https://example.invalid/review#section"
        self.assertEqual("ready", self.check()["conclusion"])
        self.m["evidence"][0]["reference"] = "https://user:secret@example.invalid/"
        self.assertError("credentials")

    def test_malformed_urls_and_paths_return_errors(self):
        for ref in ("https://[broken", "https://host:notaport/a", "https://bad host/a", "nul\x00path"):
            with self.subTest(ref=ref):
                self.m["evidence"][0]["reference"] = ref
                self.assertEqual("failed", self.check()["conclusion"])

    def test_pending_review_dangling_evidence_is_error(self):
        self.m["coverage_review"] = {"status": "pending", "evidence": ["UNKNOWN"]}
        self.assertError("unknown reference")

    def test_unknown_stage_or_tag_not_silently_ignored(self):
        self.m["cases"][0]["whitebox"]["status"] = "pass"
        self.assertError("invalid status")
        self.m["cases"][0]["whitebox"]["status"] = "passed"
        self.m["scenarios"][0]["tags"] = ["externl"]
        self.assertError("tags only allow")

    def test_malformed_types_and_json_do_not_traceback(self):
        for value in ([], None, {}, {"schema_version": True, "evidence": [None], "cases": [1]}):
            with self.subTest(value=value):
                self.path.write_text(json.dumps(value))
                self.assertEqual("failed", workflow.check_manifest(self.path)["conclusion"])
        self.path.write_text("{broken")
        self.assertEqual("failed", workflow.check_manifest(self.path)["conclusion"])

    def test_cli_pending_and_complete_exit_codes(self):
        self.m["coverage_review"] = {"status": "pending"}
        self.check()
        cmd = [sys.executable, str(SCRIPT), "--manifest", str(self.path), "--json"]
        normal = subprocess.run(cmd, text=True, capture_output=True)
        strict = subprocess.run(cmd + ["--require-complete"], text=True, capture_output=True)
        self.assertEqual(0, normal.returncode, normal.stderr)
        self.assertEqual("pending", json.loads(normal.stdout)["conclusion"])
        self.assertEqual(1, strict.returncode)

    def test_cli_hash_matches_snapshot(self):
        self.check()
        result = subprocess.run([sys.executable, str(SCRIPT), "--manifest", str(self.path),
                                 "--print-design-hash"], text=True, capture_output=True)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(workflow.design_fingerprint(self.m), result.stdout.strip())

    def test_frontend_repo_requires_at_least_one_ui_case_on_deliver(self):
        fe_rev = {"backend/erp_api": "123456789abcdef", "frontend/erp_fe": "fedcba987654321"}
        self.m["revisions"] = fe_rev
        for ev in self.m["evidence"]:
            ev["revision"] = fe_rev
        self.approve()
        result = self.check("deliver")
        self.assertEqual("pending", result["conclusion"], result)
        self.assertTrue(any("frontend repository or UI source anchors" in g for g in result["gaps"]), result)

        self.m["scenarios"][0]["tags"] = ["ui"]
        self.m["cases"][0]["ui"] = {"status": "passed", "required": True, "evidence_ids": ["EV-X"]}
        self.approve()
        self.assertEqual("ready", self.check("deliver")["conclusion"])

    def test_ui_source_anchor_requires_ui_case_on_deliver(self):
        manifest = copy.deepcopy(self.m)
        manifest["system_context"] = {
            "mode": "repository",
            "anchors": [{"repo": "web", "path": "src/views/OrderDetail.vue"}],
        }
        self.assertTrue(workflow._has_frontend_surface(manifest, {"web": "1234567"}))
        self.assertFalse(workflow._has_frontend_surface(self.m, {"backend": "1234567"}))


if __name__ == "__main__":
    unittest.main()
